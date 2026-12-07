from django.contrib import admin

from .models import (
    ConfiguracaoPrecificacao,
    ItemPrecificacao,
    Material,
    Precificacao,
    Produto,
    UtilizacaoMaterial,
)


@admin.register(Material)
class MaterialAdmin(admin.ModelAdmin):
    list_display = ("nome", "usuario", "unidade_medida", "custo_unitario")
    search_fields = ("nome", "usuario__username")
    list_filter = ("unidade_medida",)


class UtilizacaoMaterialInline(admin.TabularInline):
    model = UtilizacaoMaterial
    extra = 0


@admin.register(Produto)
class ProdutoAdmin(admin.ModelAdmin):
    list_display = ("nome", "usuario", "tempo_producao")
    search_fields = ("nome", "usuario__username")
    inlines = (UtilizacaoMaterialInline,)


@admin.register(ConfiguracaoPrecificacao)
class ConfiguracaoPrecificacaoAdmin(admin.ModelAdmin):
    list_display = ("usuario", "valor_hora", "margem_padrao", "comissao_imposto")
    search_fields = ("usuario__username",)


class ItemPrecificacaoInline(admin.TabularInline):
    model = ItemPrecificacao
    extra = 0
    can_delete = False
    readonly_fields = ("material_nome", "unidade", "quantidade", "custo_unitario", "subtotal")
    fields = readonly_fields

    def has_add_permission(self, request, obj=None):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(Precificacao)
class PrecificacaoAdmin(admin.ModelAdmin):
    list_display = ("produto_nome", "usuario", "data", "custo_unitario", "preco_sugerido")
    list_filter = ("data",)
    search_fields = ("produto_nome", "usuario__username")
    readonly_fields = tuple(field.name for field in Precificacao._meta.fields)
    inlines = (ItemPrecificacaoInline,)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
