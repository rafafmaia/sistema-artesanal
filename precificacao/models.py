from decimal import Decimal

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator
from django.db import models
from django.db.models import Q


class Material(models.Model):
    class Unidade(models.TextChoices):
        NOVELO = "novelo", "Novelo (100 g)"
        QUILOGRAMA = "kg", "Quilograma (kg)"
        GRAMA = "g", "Grama (g)"
        METRO = "m", "Metro (m)"
        UNIDADE = "unidade", "Unidade"

    usuario = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="materiais",
    )
    nome = models.CharField(max_length=120)
    unidade_medida = models.CharField(max_length=16, choices=Unidade.choices)
    custo_unitario = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("0"))],
    )

    class Meta:
        ordering = ["nome", "id"]
        constraints = [
            models.UniqueConstraint(fields=["usuario", "nome"], name="unique_material_per_user")
        ]
        verbose_name = "material"
        verbose_name_plural = "materiais"

    def __str__(self):
        return self.nome


class Produto(models.Model):
    usuario = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="produtos",
    )
    nome = models.CharField(max_length=140)
    descricao = models.TextField(blank=True)
    tempo_producao = models.DecimalField(
        max_digits=8,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("0.01"))],
    )
    materiais = models.ManyToManyField(
        Material,
        through="UtilizacaoMaterial",
        related_name="produtos",
    )

    class Meta:
        ordering = ["nome", "id"]
        constraints = [
            models.UniqueConstraint(fields=["usuario", "nome"], name="unique_product_per_user")
        ]
        verbose_name = "produto"
        verbose_name_plural = "produtos"

    def __str__(self):
        return self.nome

    def custo_materia_prima(self):
        return sum(
            (
                uso.quantidade * uso.material.custo_unitario
                for uso in self.utilizacoes.select_related("material").all()
            ),
            Decimal("0"),
        )


class UtilizacaoMaterial(models.Model):
    produto = models.ForeignKey(
        Produto,
        on_delete=models.CASCADE,
        related_name="utilizacoes",
    )
    material = models.ForeignKey(
        Material,
        on_delete=models.PROTECT,
        related_name="utilizacoes",
    )
    quantidade = models.DecimalField(
        max_digits=12,
        decimal_places=4,
        validators=[MinValueValidator(Decimal("0.0001"))],
    )

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["produto", "material"],
                name="unique_material_per_product",
            )
        ]
        verbose_name = "material utilizado"
        verbose_name_plural = "materiais utilizados"

    def clean(self):
        super().clean()
        if self.produto_id and self.material_id:
            if self.produto.usuario_id != self.material.usuario_id:
                raise ValidationError("O material precisa pertencer à mesma conta do produto.")

    def __str__(self):
        return f"{self.quantidade} × {self.material}"


class ConfiguracaoPrecificacao(models.Model):
    usuario = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="configuracao_precificacao",
    )
    valor_hora = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        null=True,
        blank=True,
        validators=[MinValueValidator(Decimal("0"))],
        verbose_name="valor da minha hora",
    )
    margem_padrao = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        default=Decimal("20.00"),
        validators=[MinValueValidator(Decimal("0"))],
    )
    comissao_imposto = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        default=Decimal("0.00"),
        validators=[MinValueValidator(Decimal("0"))],
    )
    custos_indiretos_mensais = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=Decimal("0.00"),
        validators=[MinValueValidator(Decimal("0"))],
    )
    capacidade_mensal = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        null=True,
        blank=True,
        validators=[MinValueValidator(Decimal("0.01"))],
    )

    class Meta:
        verbose_name = "configuração de precificação"
        verbose_name_plural = "configurações de precificação"

    def __str__(self):
        return f"Configuração de {self.usuario}"

    def custo_indireto_por_peca(self):
        if not self.custos_indiretos_mensais or not self.capacidade_mensal:
            return Decimal("0")
        return self.custos_indiretos_mensais / self.capacidade_mensal

    def clean(self):
        super().clean()
        if self.margem_padrao is not None and self.comissao_imposto is not None:
            if self.margem_padrao + self.comissao_imposto >= Decimal("100"):
                raise ValidationError(
                    "Margem + comissão/imposto não pode chegar a 100 %."
                )


class Precificacao(models.Model):
    usuario = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="precificacoes",
    )
    produto = models.ForeignKey(
        Produto,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="precificacoes",
    )
    produto_nome = models.CharField(max_length=140)
    idempotency_token = models.CharField(max_length=64, null=True, blank=True)
    data = models.DateTimeField(auto_now_add=True)
    tempo_producao = models.DecimalField(max_digits=12, decimal_places=4)
    valor_hora = models.DecimalField(max_digits=12, decimal_places=8)
    margem_percentual = models.DecimalField(max_digits=8, decimal_places=4)
    comissao_percentual = models.DecimalField(max_digits=8, decimal_places=4)
    custo_material = models.DecimalField(max_digits=30, decimal_places=16)
    custo_mao_de_obra = models.DecimalField(max_digits=30, decimal_places=16)
    custo_indireto_aplicado = models.DecimalField(max_digits=30, decimal_places=16)
    custo_unitario = models.DecimalField(max_digits=30, decimal_places=16)
    margem_aplicada = models.DecimalField(max_digits=30, decimal_places=16)
    tributos_aplicados = models.DecimalField(max_digits=30, decimal_places=16)
    preco_sugerido = models.DecimalField(max_digits=30, decimal_places=16)

    class Meta:
        ordering = ["-data", "-id"]
        constraints = [
            models.UniqueConstraint(
                fields=["usuario", "idempotency_token"],
                condition=Q(idempotency_token__isnull=False),
                name="unique_pricing_token_per_user",
            )
        ]
        verbose_name = "precificação"
        verbose_name_plural = "precificações"

    def __str__(self):
        return f"{self.produto_nome} — {self.data:%d/%m/%Y}"

    def save(self, *args, **kwargs):
        if self.pk and Precificacao.objects.filter(pk=self.pk).exists():
            raise ValidationError("Uma precificação salva não pode ser alterada.")
        super().save(*args, **kwargs)


class ItemPrecificacao(models.Model):
    """Tabela auxiliar do histórico: um item por material usado na precificação.

    É uma cópia (snapshot) dos valores no dia do cálculo. O vínculo com `Material`
    é opcional e serve só para navegação; nome, unidade, quantidade e custo ficam
    gravados aqui e não mudam se o material for editado ou excluído.
    """

    precificacao = models.ForeignKey(
        Precificacao,
        on_delete=models.CASCADE,
        related_name="itens",
    )
    material = models.ForeignKey(
        Material,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="itens_precificacao",
    )
    ordem = models.PositiveSmallIntegerField(default=0)
    material_nome = models.CharField(max_length=120)
    unidade = models.CharField(max_length=40)
    quantidade = models.DecimalField(max_digits=12, decimal_places=4)
    custo_unitario = models.DecimalField(max_digits=12, decimal_places=2)
    subtotal = models.DecimalField(max_digits=30, decimal_places=16)

    class Meta:
        ordering = ["ordem", "id"]
        verbose_name = "item da precificação"
        verbose_name_plural = "itens da precificação"

    def __str__(self):
        return f"{self.quantidade} × {self.material_nome}"

    def save(self, *args, **kwargs):
        if self.pk and ItemPrecificacao.objects.filter(pk=self.pk).exists():
            raise ValidationError("Um item de precificação salvo não pode ser alterado.")
        super().save(*args, **kwargs)
