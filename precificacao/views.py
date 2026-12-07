import uuid
from decimal import Decimal

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.db.models import Count, ProtectedError
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse

from .forms import (
    ConfiguracaoForm,
    MaterialForm,
    MaterialUseFormSet,
    PricingForm,
    ProductForm,
)
from .models import (
    ConfiguracaoPrecificacao,
    ItemPrecificacao,
    Material,
    Precificacao,
    Produto,
    UtilizacaoMaterial,
)
from .servicos import calcular, itens_do_calculo

PENDING_KEY = "precificacao_pending"


def _owned_materials(user):
    return Material.objects.filter(usuario=user)


def _owned_products(user):
    return Produto.objects.filter(usuario=user)


def _product_usages(product):
    return list(
        product.utilizacoes.select_related("material")
        .filter(material__usuario=product.usuario)
        .order_by("material__nome", "id")
        .values(
            "material_id",
            "material__nome",
            "material__unidade_medida",
            "quantidade",
            "material__custo_unitario",
        )
    )


def _service_usages(product):
    return [
        {
            "material_id": row["material_id"],
            "material_nome": row["material__nome"],
            "unidade": Material.Unidade(row["material__unidade_medida"]).label,
            "quantidade": row["quantidade"],
            "custo_unitario": row["material__custo_unitario"],
        }
        for row in _product_usages(product)
    ]


def _price_portions(result):
    price = result["preco_sugerido"]
    parts = [
        ("raw", "Matéria-prima", result["custo_material"], "#836126", "#f2ead7"),
        ("labor", "Mão de obra", result["custo_mao_de_obra"], "#a94e36", "#f4e2d9"),
        ("indirect", "Custo indireto", result["custo_indireto_aplicado"], "#426456", "#e3ece4"),
        ("margin", "Margem de lucro", result["margem_aplicada"], "#68505c", "#eee5e9"),
        ("commission", "Comissão/imposto", result["tributos_aplicados"], "#74734e", "#eff0df"),
    ]
    return [
        {
            "key": key,
            "label": label,
            "amount": amount,
            "percent": amount / price * Decimal("100") if price else Decimal("0"),
            # largura em CSS precisa de ponto decimal, independente do idioma da página
            "width": f"{amount / price * Decimal('100') if price else Decimal('0'):.2f}",
            "color": color,
            "tone": tone,
        }
        for key, label, amount, color, tone in parts
    ]


def _composition_gradient(portions):
    cursor = Decimal("0")
    segments = []
    for part in portions:
        end = cursor + Decimal(part["width"])
        segments.append(f'{part["color"]} {cursor:.2f}% {end:.2f}%')
        cursor = end
    return "conic-gradient(" + ", ".join(segments) + ")"


def _serialize_items(items):
    return [
        {key: (str(value) if value is not None else None) for key, value in item.items()}
        for item in items
    ]


def _display_items(serialized):
    keys = ("quantidade", "custo_unitario", "subtotal")
    return [
        {**item, **{key: Decimal(item[key]) for key in keys}}
        for item in serialized or []
    ]


def _result_context(product_name, result, items=None):
    result = {key: Decimal(value) for key, value in result.items()}
    portions = _price_portions(result)
    return {
        "product_name": product_name,
        "result": result,
        "portions": portions,
        "composition_gradient": _composition_gradient(portions),
        "items": _display_items(items),
    }


@login_required
def materials(request):
    edit_id = request.GET.get("editar")
    instance = get_object_or_404(_owned_materials(request.user), pk=edit_id) if edit_id else None
    form = MaterialForm(request.POST or None, instance=instance)
    if request.method == "POST" and form.is_valid():
        duplicate = _owned_materials(request.user).filter(nome=form.cleaned_data["nome"])
        if instance:
            duplicate = duplicate.exclude(pk=instance.pk)
        if duplicate.exists():
            form.add_error("nome", "Você já cadastrou um material com esse nome.")
        else:
            try:
                material = form.save(commit=False)
                material.usuario = request.user
                material.save()
                messages.success(request, "Material salvo com sucesso.")
                return redirect("materials")
            except IntegrityError:
                form.add_error("nome", "Você já cadastrou um material com esse nome.")
    rows = _owned_materials(request.user)
    return render(
        request,
        "precificacao/materials.html",
        {
            "form": form,
            "materials": rows,
            "editing": instance,
            "active": "materials",
            "page_title": "Cadastro de materiais",
            "page_subtitle": "Organize os custos de compra que você usa em cada peça.",
            "page_kicker": "CADASTRO · 01",
            "page_number": "01",
        },
    )


@login_required
def material_delete(request, pk):
    material = get_object_or_404(_owned_materials(request.user), pk=pk)
    affected = _owned_products(request.user).filter(
        utilizacoes__material=material
    ).distinct()
    if request.method == "POST":
        if affected.exists():
            messages.error(
                request,
                "Este material está sendo usado. Remova-o dos produtos antes de excluir.",
            )
            return redirect("materials")
        try:
            material.delete()
            messages.success(request, "Material excluído.")
        except ProtectedError:
            messages.error(
                request,
                "Este material está sendo usado. Remova-o dos produtos antes de excluir.",
            )
        return redirect("materials")
    return render(
        request,
        "precificacao/confirm_delete.html",
        {
            "object_name": material.nome,
            "object_type": "material",
            "blocked": affected.exists(),
            "affected_products": affected,
            "cancel_url": reverse("materials"),
            "confirm_url": reverse("material-delete", args=[material.pk]),
            "active": "materials",
            "page_title": "Excluir material",
            "page_subtitle": "Revise o uso deste material antes de continuar.",
            "page_kicker": "CADASTRO · 01",
            "page_number": "01",
        },
    )


@login_required
def products(request):
    rows = (
        _owned_products(request.user)
        .annotate(material_count=Count("utilizacoes", distinct=True))
        .prefetch_related("utilizacoes__material")
    )
    return render(
        request,
        "precificacao/products.html",
        {
            "products": rows,
            "materials_exist": _owned_materials(request.user).exists(),
            "active": "products",
            "page_title": "Produtos",
            "page_subtitle": "Peças cadastradas e o custo atual de seus materiais.",
            "page_kicker": "CADASTRO · 02",
            "page_number": "02",
        },
    )


@login_required
def product_form(request, pk=None):
    instance = get_object_or_404(_owned_products(request.user), pk=pk) if pk else None
    form = ProductForm(request.POST or None, instance=instance)
    formset_kwargs = {"instance": instance, "form_kwargs": {"user": request.user}}
    formset = MaterialUseFormSet(request.POST or None, **formset_kwargs)
    if request.method == "POST" and form.is_valid() and formset.is_valid():
        duplicate = _owned_products(request.user).filter(nome=form.cleaned_data["nome"])
        if instance:
            duplicate = duplicate.exclude(pk=instance.pk)
        if duplicate.exists():
            form.add_error("nome", "Você já cadastrou um produto com esse nome.")
        else:
            try:
                with transaction.atomic():
                    product = form.save(commit=False)
                    product.usuario = request.user
                    product.save()
                    formset.instance = product
                    formset.save()
                messages.success(request, "Produto salvo com sucesso.")
                return redirect("products")
            except (IntegrityError, ValidationError):
                form.add_error(None, "Confira os materiais e tente salvar novamente.")
    total = Decimal("0")
    if instance:
        total = instance.custo_materia_prima()
    material_costs = {
        str(material.pk): str(material.custo_unitario)
        for material in _owned_materials(request.user)
    }
    return render(
        request,
        "precificacao/product_form.html",
        {
            "form": form,
            "formset": formset,
            "product": instance,
            "material_count": _owned_materials(request.user).count(),
            "material_costs": material_costs,
            "raw_cost": total,
            "active": "products",
            "page_title": "Ficha do produto",
            "page_subtitle": "Cadastre o tempo de produção e os materiais por peça.",
            "page_kicker": "CADASTRO · 03",
            "page_number": "03",
        },
    )


@login_required
def product_delete(request, pk):
    product = get_object_or_404(_owned_products(request.user), pk=pk)
    if request.method == "POST":
        product.delete()
        messages.success(request, "Produto excluído. As precificações salvas foram preservadas.")
        return redirect("products")
    return render(
        request,
        "precificacao/confirm_delete.html",
        {
            "object_name": product.nome,
            "object_type": "produto",
            "blocked": False,
            "cancel_url": reverse("products"),
            "confirm_url": reverse("product-delete", args=[product.pk]),
            "active": "products",
            "page_title": "Excluir produto",
            "page_subtitle": "O histórico de precificações continuará disponível.",
            "page_kicker": "CADASTRO · 02",
            "page_number": "02",
        },
    )


def _pricing_initial_form(request, config, product, data=None):
    initial = None
    if data is None:
        initial = {}
        if product:
            initial["produto"] = product
            initial["tempo_producao"] = product.tempo_producao
    return PricingForm(data, user=request.user, config=config, initial_product=product, initial=initial)


@login_required
def pricing(request, produto_id=None):
    config, _ = ConfiguracaoPrecificacao.objects.get_or_create(usuario=request.user)
    product_qs = _owned_products(request.user).prefetch_related("utilizacoes__material")
    selected_product = None
    selected_id = request.POST.get("produto") if request.method == "POST" else None
    if selected_id:
        selected_product = product_qs.filter(pk=selected_id).first()
    elif produto_id:
        selected_product = get_object_or_404(product_qs, pk=produto_id)
    elif product_qs.exists():
        selected_product = product_qs.first()

    form = _pricing_initial_form(
        request,
        config,
        selected_product,
        request.POST if request.method == "POST" else None,
    )
    result_context = {}
    saved = False
    can_calculate = bool(selected_product and _product_usages(selected_product))
    has_hourly_rate = config.valor_hora is not None

    if request.method == "POST":
        action = request.POST.get("action", "calculate")
        if form.is_valid():
            product = form.cleaned_data["produto"]
            selected_product = product
            can_calculate = bool(_product_usages(product))
            if not can_calculate:
                form.add_error("produto", "Este produto ainda não tem materiais cadastrados.")
            elif not has_hourly_rate and not form.cleaned_data.get("valor_hora"):
                form.add_error("valor_hora", "Configure o valor da minha hora antes de calcular.")
            else:
                settings_hourly_rate = form.cleaned_data["valor_hora"]
                pending = request.session.get(PENDING_KEY, {})
                token = request.POST.get("calculation_token")
                clean_values = {
                    "produto_id": str(product.pk),
                    "tempo_producao": str(form.cleaned_data["tempo_producao"]),
                    "valor_hora": str(settings_hourly_rate),
                    "margem_percentual": str(form.cleaned_data["margem_percentual"]),
                    "comissao_percentual": str(form.cleaned_data["comissao_percentual"]),
                }
                if action == "save":
                    expected = pending.get("token")
                    if pending.get("saved") and token == expected:
                        saved = True
                        result = pending["result"]
                        product_name = pending["product_name"]
                        result_context = _result_context(product_name, result, pending.get("items"))
                        messages.info(request, "Esta precificação já está salva no histórico.")
                    elif (
                        not expected
                        or token != expected
                        or pending.get("inputs") != clean_values
                        or not pending.get("items")
                    ):
                        form.add_error(
                            None,
                            "Os parâmetros mudaram ou o cálculo expirou. Calcule novamente antes de salvar.",
                        )
                    else:
                        try:
                            with transaction.atomic():
                                snapshot, created = Precificacao.objects.get_or_create(
                                    usuario=request.user,
                                    idempotency_token=token,
                                    defaults={
                                        "produto": product,
                                        "produto_nome": pending["product_name"],
                                        **pending["result"],
                                    },
                                )
                                if created:
                                    ItemPrecificacao.objects.bulk_create(
                                        ItemPrecificacao(
                                            precificacao=snapshot,
                                            material_id=item["material_id"],
                                            ordem=item["ordem"],
                                            material_nome=item["material_nome"],
                                            unidade=item["unidade"],
                                            quantidade=Decimal(item["quantidade"]),
                                            custo_unitario=Decimal(item["custo_unitario"]),
                                            subtotal=Decimal(item["subtotal"]),
                                        )
                                        for item in pending["items"]
                                    )
                            pending["saved"] = True
                            pending["saved_id"] = snapshot.pk
                            request.session[PENDING_KEY] = pending
                            request.session.modified = True
                            saved = True
                            result = pending["result"]
                            result_context = _result_context(
                                pending["product_name"], result, pending["items"]
                            )
                            if created:
                                messages.success(request, "Precificação salva no histórico.")
                            else:
                                messages.info(request, "Esta precificação já está salva no histórico.")
                        except (IntegrityError, TypeError):
                            form.add_error(None, "Não foi possível salvar esta precificação. Tente calcular novamente.")
                else:
                    usages = _service_usages(product)
                    result = calcular(
                        usages,
                        form.cleaned_data["tempo_producao"],
                        settings_hourly_rate,
                        form.cleaned_data["margem_percentual"],
                        form.cleaned_data["comissao_percentual"],
                        config.custos_indiretos_mensais,
                        config.capacidade_mensal,
                    )
                    token = request.POST.get("calculation_token")
                    if (
                        not token
                        or pending.get("inputs") != clean_values
                        or pending.get("token") != token
                    ):
                        token = uuid.uuid4().hex
                    pending = {
                        "token": token,
                        "inputs": clean_values,
                        "product_name": product.nome,
                        "result": {key: str(value) for key, value in result.items()},
                        "items": _serialize_items(itens_do_calculo(usages)),
                    }
                    try:
                        with transaction.atomic():
                            snapshot, created = Precificacao.objects.get_or_create(
                                usuario=request.user,
                                idempotency_token=token,
                                defaults={
                                    "produto": product,
                                    "produto_nome": product.nome,
                                    **result,
                                },
                            )
                            if created:
                                ItemPrecificacao.objects.bulk_create(
                                    ItemPrecificacao(
                                        precificacao=snapshot,
                                        material_id=item["material_id"],
                                        ordem=item["ordem"],
                                        material_nome=item["material_nome"],
                                        unidade=item["unidade"],
                                        quantidade=Decimal(item["quantidade"]),
                                        custo_unitario=Decimal(item["custo_unitario"]),
                                        subtotal=Decimal(item["subtotal"]),
                                    )
                                    for item in pending["items"]
                                )
                        pending["saved"] = True
                        pending["saved_id"] = snapshot.pk
                        request.session[PENDING_KEY] = pending
                        request.session.modified = True
                        saved = True
                    except (IntegrityError, TypeError):
                        form.add_error(None, "Não foi possível salvar esta precificação no histórico.")
                    result_context = _result_context(
                        product.nome, result, pending["items"]
                    )
                    result_context["calculation_token"] = token
        elif action == "save":
            pending = request.session.get(PENDING_KEY, {})
            if pending.get("saved") and request.POST.get("calculation_token") == pending.get("token"):
                saved = True
                result_context = _result_context(
                    pending["product_name"],
                    {key: Decimal(value) for key, value in pending["result"].items()},
                    pending.get("items"),
                )

    pending = request.session.get(PENDING_KEY, {})
    if not result_context and pending.get("saved"):
        result_context = _result_context(
            pending["product_name"],
            {key: Decimal(value) for key, value in pending["result"].items()},
            pending.get("items"),
        )
        result_context["calculation_token"] = pending["token"]
        saved = True

    return render(
        request,
        "precificacao/pricing.html",
        {
            "form": form,
            "config": config,
            "products_exist": product_qs.exists(),
            "selected_product": selected_product,
            "can_calculate": can_calculate,
            "has_hourly_rate": has_hourly_rate,
            "saved": saved,
            "active": "pricing",
            "page_title": "Precificar",
            "page_subtitle": "Veja cada custo da sua peça — inclusive o valor do seu trabalho.",
            "page_kicker": "CÁLCULO · 04",
            "page_number": "04",
            **result_context,
        },
    )


@login_required
def history(request):
    query = request.GET.get("q", "").strip()
    rows = Precificacao.objects.filter(usuario=request.user)
    if query:
        rows = rows.filter(produto_nome__icontains=query)
    return render(
        request,
        "precificacao/history.html",
        {
            "records": rows,
            "query": query,
            "has_any_records": Precificacao.objects.filter(usuario=request.user).exists(),
            "active": "history",
            "page_title": "Histórico de precificações",
            "page_subtitle": "Consulte os cálculos que você salvou, sem alterar o que já foi feito.",
            "page_kicker": "ACOMPANHAMENTO · 05",
            "page_number": "05",
        },
    )


@login_required
def history_detail(request, pk):
    record = get_object_or_404(Precificacao.objects.filter(usuario=request.user), pk=pk)
    result = {
        "preco_sugerido": record.preco_sugerido,
        "custo_material": record.custo_material,
        "custo_mao_de_obra": record.custo_mao_de_obra,
        "custo_indireto_aplicado": record.custo_indireto_aplicado,
        "custo_unitario": record.custo_unitario,
        "margem_aplicada": record.margem_aplicada,
        "tributos_aplicados": record.tributos_aplicados,
    }
    portions = _price_portions(result)
    return render(
        request,
        "precificacao/history_detail.html",
        {
            "record": record,
            "items": record.itens.all(),
            "portions": portions,
            "composition_gradient": _composition_gradient(portions),
            "active": "history",
            "page_title": "Detalhe da precificação",
            "page_subtitle": "Os valores guardados no dia do cálculo, para consulta.",
            "page_kicker": "ACOMPANHAMENTO · 06",
            "page_number": "06",
        },
    )


@login_required
def settings(request):
    config, _ = ConfiguracaoPrecificacao.objects.get_or_create(usuario=request.user)
    form = ConfiguracaoForm(request.POST or None, instance=config)
    if request.method == "POST" and form.is_valid():
        saved_config = form.save(commit=False)
        saved_config.usuario = request.user
        saved_config.save()
        messages.success(request, "Configurações salvas.")
        return redirect("settings")
    return render(
        request,
        "precificacao/settings.html",
        {
            "form": form,
            "config": config,
            "indirect_per_piece": config.custo_indireto_por_peca(),
            "active": "settings",
            "page_title": "Configurações",
            "page_subtitle": "Defina seus valores padrão para cada novo cálculo.",
            "page_kicker": "PREFERÊNCIAS · 07",
            "page_number": "07",
        },
    )
