from django import forms
from django.core.exceptions import ValidationError
from django.forms import inlineformset_factory

from core.forms import DecimalInput, StyledFormMixin

from .models import (
    ConfiguracaoPrecificacao,
    Material,
    Produto,
    UtilizacaoMaterial,
)

class MaterialForm(StyledFormMixin, forms.ModelForm):
    class Meta:
        model = Material
        fields = ["nome", "unidade_medida", "custo_unitario"]
        widgets = {
            "nome": forms.TextInput(attrs={"placeholder": "Ex.: Linha de algodão"}),
            "custo_unitario": DecimalInput(attrs={"placeholder": "0,00"}),
        }
        localized_fields = ["custo_unitario"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.apply_styles()
        self.fields["custo_unitario"].localize = True


class ProductForm(StyledFormMixin, forms.ModelForm):
    class Meta:
        model = Produto
        fields = ["nome", "descricao", "tempo_producao"]
        widgets = {
            "nome": forms.TextInput(attrs={"placeholder": "Ex.: Amigurumi Coelhinho"}),
            "descricao": forms.Textarea(attrs={"rows": 3, "placeholder": "Detalhes opcionais da peça"}),
            "tempo_producao": DecimalInput(attrs={"placeholder": "4,5"}),
        }
        localized_fields = ["tempo_producao"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.apply_styles()
        self.fields["tempo_producao"].localize = True


class UtilizacaoMaterialForm(StyledFormMixin, forms.ModelForm):
    class Meta:
        model = UtilizacaoMaterial
        fields = ["material", "quantidade"]
        widgets = {
            "quantidade": DecimalInput(attrs={"placeholder": "1"}),
        }
        localized_fields = ["quantidade"]

    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.apply_styles()
        self.user = user
        self.fields["quantidade"].localize = True
        if user is not None:
            self.fields["material"].queryset = Material.objects.filter(usuario=user)
        self.fields["material"].empty_label = "Selecione um material"

    def clean(self):
        cleaned = super().clean()
        material = cleaned.get("material")
        if material and self.user and material.usuario_id != self.user.pk:
            raise ValidationError("Escolha um material da sua conta.")
        return cleaned


MaterialUseFormSet = inlineformset_factory(
    Produto,
    UtilizacaoMaterial,
    form=UtilizacaoMaterialForm,
    fields=["material", "quantidade"],
    extra=1,
    can_delete=True,
    min_num=1,
    validate_min=True,
)


class ConfiguracaoForm(StyledFormMixin, forms.ModelForm):
    class Meta:
        model = ConfiguracaoPrecificacao
        fields = [
            "valor_hora",
            "margem_padrao",
            "comissao_imposto",
            "custos_indiretos_mensais",
            "capacidade_mensal",
        ]
        widgets = {
            "valor_hora": DecimalInput(attrs={"placeholder": "0,00"}),
            "margem_padrao": DecimalInput(attrs={"placeholder": "20"}),
            "comissao_imposto": DecimalInput(attrs={"placeholder": "0"}),
            "custos_indiretos_mensais": DecimalInput(attrs={"placeholder": "0,00"}),
            "capacidade_mensal": DecimalInput(attrs={"placeholder": "Ex.: 30"}),
        }
        localized_fields = [
            "valor_hora",
            "margem_padrao",
            "comissao_imposto",
            "custos_indiretos_mensais",
            "capacidade_mensal",
        ]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.apply_styles()
        for name in self.fields:
            self.fields[name].localize = True
        self.fields["valor_hora"].required = True
        self.fields["margem_padrao"].help_text = "Percentual do preço de venda."
        self.fields["capacidade_mensal"].required = False

    def clean(self):
        cleaned = super().clean()
        margem = cleaned.get("margem_padrao")
        comissao = cleaned.get("comissao_imposto")
        if margem is not None and comissao is not None and margem + comissao >= 100:
            raise ValidationError(
                "Margem + comissão/imposto não pode chegar a 100 %."
            )
        return cleaned


class PricingForm(StyledFormMixin, forms.Form):
    produto = forms.ModelChoiceField(queryset=Produto.objects.none(), label="Produto")
    tempo_producao = forms.DecimalField(
        label="Tempo (h)",
        min_value=0.01,
        max_digits=8,
        decimal_places=2,
        localize=True,
        widget=DecimalInput(attrs={"inputmode": "decimal"}),
    )
    valor_hora = forms.DecimalField(
        label="Valor da minha hora (R$)",
        min_value=0,
        max_digits=12,
        decimal_places=2,
        localize=True,
        widget=DecimalInput(attrs={"inputmode": "decimal"}),
    )
    margem_percentual = forms.DecimalField(
        label="Margem (% do preço de venda)",
        min_value=0,
        max_digits=5,
        decimal_places=2,
        localize=True,
        widget=DecimalInput(attrs={"inputmode": "decimal"}),
    )
    comissao_percentual = forms.DecimalField(
        label="Comissão/imposto (%)",
        min_value=0,
        max_digits=5,
        decimal_places=2,
        localize=True,
        widget=DecimalInput(attrs={"inputmode": "decimal"}),
    )

    def __init__(self, *args, user=None, config=None, initial_product=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.apply_styles()
        if user is not None:
            self.fields["produto"].queryset = Produto.objects.filter(usuario=user)
        if initial_product is not None:
            self.initial["produto"] = initial_product
        if config is not None:
            if config.valor_hora is not None:
                self.initial.setdefault("valor_hora", config.valor_hora)
            self.initial.setdefault("margem_percentual", config.margem_padrao)
            self.initial.setdefault("comissao_percentual", config.comissao_imposto)
        self.fields["produto"].widget.attrs["class"] = "control"

    def clean(self):
        cleaned = super().clean()
        margem = cleaned.get("margem_percentual")
        comissao = cleaned.get("comissao_percentual")
        if margem is not None and comissao is not None and margem + comissao >= 100:
            raise ValidationError(
                "Margem + comissão/imposto não pode chegar a 100 %."
            )
        return cleaned
