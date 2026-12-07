from django.urls import path

from . import views

urlpatterns = [
    path("", views.materials, name="home"),
    path("materiais/", views.materials, name="materials"),
    path("materiais/<int:pk>/excluir/", views.material_delete, name="material-delete"),
    path("produtos/", views.products, name="products"),
    path("produtos/novo/", views.product_form, name="product-create"),
    path("produtos/<int:pk>/editar/", views.product_form, name="product-edit"),
    path("produtos/<int:pk>/excluir/", views.product_delete, name="product-delete"),
    path("precificar/", views.pricing, name="pricing"),
    path("precificar/<int:produto_id>/", views.pricing, name="pricing-product"),
    path("historico/", views.history, name="history"),
    path("historico/<int:pk>/", views.history_detail, name="history-detail"),
    path("configuracoes/", views.settings, name="settings"),
]
