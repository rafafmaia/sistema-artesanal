from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse

from precificacao.forms import ConfiguracaoForm
from precificacao.models import (
    ConfiguracaoPrecificacao,
    ItemPrecificacao,
    Material,
    Precificacao,
    Produto,
    UtilizacaoMaterial,
)
from precificacao.servicos import calcular, itens_do_calculo

User = get_user_model()


class PricingServiceTests(TestCase):
    def setUp(self):
        self.materials = [
            {"quantidade": Decimal("1"), "custo_unitario": Decimal("8.50")},
            {"quantidade": Decimal("0.05"), "custo_unitario": Decimal("32.00")},
            {"quantidade": Decimal("2"), "custo_unitario": Decimal("0.35")},
        ]

    def test_acceptance_example_uses_sale_price_percentages(self):
        result = calcular(
            self.materials,
            Decimal("4.5"),
            Decimal("4.00"),
            Decimal("20"),
            Decimal("8"),
            Decimal("72"),
            Decimal("30"),
        )
        self.assertEqual(result["custo_material"], Decimal("10.80"))
        self.assertEqual(result["custo_mao_de_obra"], Decimal("18.000"))
        self.assertEqual(result["custo_indireto_aplicado"], Decimal("2.4"))
        self.assertEqual(result["custo_unitario"], Decimal("31.200"))
        self.assertEqual(
            result["preco_sugerido"].quantize(Decimal("0.01")),
            Decimal("43.33"),
        )
        self.assertEqual(
            result["margem_aplicada"].quantize(Decimal("0.01")),
            Decimal("8.67"),
        )
        self.assertEqual(
            result["tributos_aplicados"].quantize(Decimal("0.01")),
            Decimal("3.47"),
        )

    def test_margin_plus_commission_at_one_hundred_is_rejected(self):
        with self.assertRaisesMessage(
            ValidationError,
            "Margem + comissão/imposto não pode chegar a 100 %.",
        ):
            calcular(
                self.materials,
                Decimal("4.5"),
                Decimal("4"),
                Decimal("92"),
                Decimal("8"),
                Decimal("0"),
                None,
            )

    def test_indirect_cost_is_zero_without_cost_or_capacity(self):
        for monthly_costs, capacity in [
            (Decimal("0"), Decimal("30")),
            (Decimal("72"), None),
            (Decimal("72"), Decimal("0")),
        ]:
            result = calcular(
                self.materials,
                Decimal("4.5"),
                Decimal("4"),
                Decimal("20"),
                Decimal("8"),
                monthly_costs,
                capacity,
            )
            self.assertEqual(result["custo_indireto_aplicado"], Decimal("0"))

    def test_settings_reject_margin_and_commission_at_one_hundred(self):
        form = ConfiguracaoForm(
            data={
                "valor_hora": "4,00",
                "margem_padrao": "92,00",
                "comissao_imposto": "8,00",
                "custos_indiretos_mensais": "0,00",
                "capacidade_mensal": "",
            }
        )
        self.assertFalse(form.is_valid())
        self.assertIn(
            "Margem + comissão/imposto não pode chegar a 100 %.",
            form.non_field_errors(),
        )


class PricingWorkflowTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="maker", password="test-password-1")
        self.other_user = User.objects.create_user(username="other", password="test-password-2")
        self.thread = Material.objects.create(
            usuario=self.user,
            nome="Linha de algodão",
            unidade_medida=Material.Unidade.NOVELO,
            custo_unitario=Decimal("8.50"),
        )
        self.fill = Material.objects.create(
            usuario=self.user,
            nome="Enchimento",
            unidade_medida=Material.Unidade.QUILOGRAMA,
            custo_unitario=Decimal("32.00"),
        )
        self.eyes = Material.objects.create(
            usuario=self.user,
            nome="Olhos",
            unidade_medida=Material.Unidade.UNIDADE,
            custo_unitario=Decimal("0.35"),
        )
        self.product = Produto.objects.create(
            usuario=self.user,
            nome="Amigurumi Coelhinho",
            tempo_producao=Decimal("4.50"),
        )
        UtilizacaoMaterial.objects.create(
            produto=self.product, material=self.thread, quantidade=Decimal("1")
        )
        UtilizacaoMaterial.objects.create(
            produto=self.product, material=self.fill, quantidade=Decimal("0.05")
        )
        UtilizacaoMaterial.objects.create(
            produto=self.product, material=self.eyes, quantidade=Decimal("2")
        )
        self.config = ConfiguracaoPrecificacao.objects.create(
            usuario=self.user,
            valor_hora=Decimal("4.00"),
            margem_padrao=Decimal("20.00"),
            comissao_imposto=Decimal("8.00"),
            custos_indiretos_mensais=Decimal("72.00"),
            capacidade_mensal=Decimal("30"),
        )
        self.client.force_login(self.user)

    def calculation_data(self, action="calculate", token=""):
        return {
            "produto": str(self.product.pk),
            "tempo_producao": "4,50",
            "valor_hora": "4,00",
            "margem_percentual": "20,00",
            "comissao_percentual": "8,00",
            "action": action,
            "calculation_token": token,
        }

    saved_before_calculate = 0

    def calculate(self, expected_price="R$ 43,33"):
        response = self.client.post(reverse("pricing"), self.calculation_data())
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, expected_price)
        self.assertEqual(
            Precificacao.objects.filter(usuario=self.user).count(),
            self.saved_before_calculate + 1,
        )
        return self.client.session["precificacao_pending"]["token"]

    def save_pending(self, token):
        return self.client.post(
            reverse("pricing"),
            self.calculation_data(action="save", token=token),
        )

    def create_snapshot(self):
        result = calcular(
            [
                {"quantidade": Decimal("1"), "custo_unitario": Decimal("8.50")},
                {"quantidade": Decimal("0.05"), "custo_unitario": Decimal("32.00")},
                {"quantidade": Decimal("2"), "custo_unitario": Decimal("0.35")},
            ],
            Decimal("4.5"),
            Decimal("4"),
            Decimal("20"),
            Decimal("8"),
            Decimal("72"),
            Decimal("30"),
        )
        return Precificacao.objects.create(
            usuario=self.user,
            produto=self.product,
            produto_nome=self.product.nome,
            **result,
        )

    def test_calculate_then_save_creates_one_immutable_snapshot_per_calculation(self):
        first_token = self.calculate()
        self.save_pending(first_token)
        self.saved_before_calculate = 1
        self.assertEqual(Precificacao.objects.filter(usuario=self.user).count(), 1)
        first = Precificacao.objects.get(usuario=self.user)
        self.assertEqual(first.custo_unitario, Decimal("31.20000000"))

        self.save_pending(first_token)
        self.assertEqual(Precificacao.objects.filter(usuario=self.user).count(), 1)

        self.thread.custo_unitario = Decimal("9.50")
        self.thread.save()
        second_token = self.calculate("R$ 44,72")
        self.save_pending(second_token)
        records = Precificacao.objects.filter(usuario=self.user).order_by("id")
        self.assertEqual(records.count(), 2)
        self.assertEqual(records[0].custo_unitario, Decimal("31.20000000"))
        self.assertEqual(records[1].custo_unitario, Decimal("32.20000000"))

    def test_snapshot_cannot_be_updated(self):
        snapshot = self.create_snapshot()
        snapshot.preco_sugerido = Decimal("1.00")
        with self.assertRaisesMessage(ValidationError, "Uma precificação salva não pode ser alterada."):
            snapshot.save()

    def test_repeated_calculate_with_the_same_token_does_not_duplicate_history(self):
        token = self.calculate()
        response = self.client.post(
            reverse("pricing"),
            self.calculation_data(token=token),
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(Precificacao.objects.filter(usuario=self.user).count(), 1)

    def test_product_deletion_preserves_history_name_and_values(self):
        snapshot = self.create_snapshot()
        snapshot.refresh_from_db()
        original_price = snapshot.preco_sugerido
        self.client.post(reverse("product-delete", args=[self.product.pk]))
        snapshot.refresh_from_db()
        self.assertIsNone(snapshot.produto)
        self.assertEqual(snapshot.produto_nome, "Amigurumi Coelhinho")
        self.assertEqual(snapshot.preco_sugerido, original_price)

    def test_material_in_use_cannot_be_deleted_and_shows_affected_product(self):
        response = self.client.get(reverse("material-delete", args=[self.thread.pk]))
        self.assertContains(response, "Este material ainda está em uso")
        self.assertContains(response, self.product.nome)
        self.client.post(reverse("material-delete", args=[self.thread.pk]))
        self.assertTrue(Material.objects.filter(pk=self.thread.pk).exists())

    def test_business_records_are_scoped_to_the_signed_in_user(self):
        record = self.create_snapshot()
        self.client.force_login(self.other_user)
        self.assertEqual(
            self.client.get(f"/produtos/{self.product.pk}/editar/").status_code,
            404,
        )
        self.assertEqual(
            self.client.get(f"/precificar/{self.product.pk}/").status_code,
            404,
        )
        self.assertEqual(
            self.client.get(reverse("history-detail", args=[record.pk])).status_code,
            404,
        )
        self.assertEqual(
            self.client.get(f"/materiais/?editar={self.thread.pk}").status_code,
            404,
        )
        self.assertEqual(Precificacao.objects.filter(usuario=self.other_user).count(), 0)

    def test_history_search_uses_the_saved_product_name(self):
        self.create_snapshot()
        response = self.client.get(reverse("history"), {"q": "coelhinho"})
        self.assertContains(response, "Amigurumi Coelhinho")
        empty_response = self.client.get(reverse("history"), {"q": "estrela"})
        self.assertContains(empty_response, "Nenhum resultado encontrado")

    # ---- tabela auxiliar do histórico (ItemPrecificacao) ----
    def save_calculation(self):
        token = self.calculate()
        self.save_pending(token)
        return Precificacao.objects.get(usuario=self.user)

    def test_saving_creates_one_item_per_material_that_adds_up_to_raw_cost(self):
        record = self.save_calculation()
        items = list(record.itens.all())
        self.assertEqual(
            [item.material_nome for item in items],
            ["Enchimento", "Linha de algodão", "Olhos"],
        )
        self.assertEqual(sum(item.subtotal for item in items), record.custo_material)
        thread = next(item for item in items if item.material_nome == "Linha de algodão")
        self.assertEqual(thread.quantidade, Decimal("1.0000"))
        self.assertEqual(thread.custo_unitario, Decimal("8.50"))
        self.assertEqual(thread.unidade, "Novelo (100 g)")
        self.assertEqual(thread.material, self.thread)

    def test_saving_twice_with_the_same_token_does_not_duplicate_items(self):
        token = self.calculate()
        self.save_pending(token)
        self.save_pending(token)
        self.assertEqual(ItemPrecificacao.objects.count(), 3)

    def test_items_keep_the_values_of_the_day_when_material_changes_or_disappears(self):
        record = self.save_calculation()
        self.thread.custo_unitario = Decimal("20.00")
        self.thread.nome = "Linha nova"
        self.thread.save()
        item = record.itens.get(material_nome="Linha de algodão")
        self.assertEqual(item.custo_unitario, Decimal("8.50"))
        self.client.post(reverse("product-delete", args=[self.product.pk]))
        self.eyes.delete()
        self.assertEqual(record.itens.count(), 3)
        eyes = record.itens.get(material_nome="Olhos")
        self.assertIsNone(eyes.material)
        self.assertEqual(eyes.subtotal, Decimal("0.70"))

    def test_saved_item_cannot_be_updated(self):
        item = self.save_calculation().itens.first()
        item.quantidade = Decimal("99")
        with self.assertRaisesMessage(ValidationError, "Um item de precificação salvo não pode ser alterado."):
            item.save()

    def test_calculation_page_previews_and_auto_saves_items(self):
        response = self.client.post(reverse("pricing"), self.calculation_data())
        self.assertContains(response, "Materiais deste cálculo")
        self.assertContains(response, "Linha de algodão")
        self.assertEqual(ItemPrecificacao.objects.count(), 3)

    def test_history_detail_lists_the_items_saved_that_day(self):
        record = self.save_calculation()
        record = Precificacao.objects.get(usuario=self.user)
        detail = self.client.get(reverse("history-detail", args=[record.pk]))
        self.assertContains(detail, "Materiais usados naquele dia")
        self.assertContains(detail, "Enchimento")
        self.assertContains(detail, "Olhos")

    def test_record_without_items_shows_totals_only_fallback(self):
        record = self.create_snapshot()
        detail = self.client.get(reverse("history-detail", args=[record.pk]))
        self.assertContains(detail, "não guardou o detalhe por material")

    def test_items_service_returns_subtotals_in_order(self):
        items = itens_do_calculo(
            [
                {"material_nome": "A", "unidade": "Unidade", "quantidade": Decimal("2"), "custo_unitario": Decimal("0.35")},
                {"material_nome": "B", "unidade": "kg", "quantidade": Decimal("0.05"), "custo_unitario": Decimal("32")},
            ]
        )
        self.assertEqual([i["ordem"] for i in items], [0, 1])
        self.assertEqual(items[0]["subtotal"], Decimal("0.70"))
        self.assertEqual(items[1]["subtotal"], Decimal("1.60"))


class DemoSeedTests(TestCase):
    def test_demo_seed_is_idempotent_and_matches_the_reference_values(self):
        call_command("seed_demo", verbosity=0)
        call_command("seed_demo", verbosity=0)
        user = User.objects.get(username="demo")
        product = Produto.objects.get(usuario=user, nome="Amigurumi Coelhinho")
        config = ConfiguracaoPrecificacao.objects.get(usuario=user)
        self.assertEqual(Material.objects.filter(usuario=user).count(), 3)
        self.assertEqual(Produto.objects.filter(usuario=user).count(), 1)
        self.assertEqual(Precificacao.objects.filter(usuario=user).count(), 2)
        self.assertEqual(ItemPrecificacao.objects.filter(precificacao__usuario=user).count(), 6)
        self.assertEqual(product.custo_materia_prima(), Decimal("10.8000"))
        self.assertEqual(product.tempo_producao * config.valor_hora, Decimal("18.0000"))
        self.assertEqual(config.custo_indireto_por_peca(), Decimal("2.4"))
        result = calcular(
            [
                {"quantidade": use.quantidade, "custo_unitario": use.material.custo_unitario}
                for use in product.utilizacoes.select_related("material")
            ],
            product.tempo_producao,
            config.valor_hora,
            config.margem_padrao,
            config.comissao_imposto,
            config.custos_indiretos_mensais,
            config.capacidade_mensal,
        )
        self.assertEqual(result["custo_unitario"], Decimal("31.2000"))
        self.assertEqual(result["preco_sugerido"].quantize(Decimal("0.01")), Decimal("43.33"))
        self.assertTrue(User.objects.get(username="demo").check_password("artesanal123"))
