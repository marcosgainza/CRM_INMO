"""
URL configuration for inmo project.

The `urlpatterns` list routes URLs to views. For more information please see:
    https://docs.djangoproject.com/en/5.2/topics/http/urls/
Examples:
Function views
    1. Add an import:  from my_app import views
    2. Add a URL to urlpatterns:  path('', views.home, name='home')
Class-based views
    1. Add an import:  from other_app.views import Home
    2. Add a URL to urlpatterns:  path('', Home.as_view(), name='home')
Including another URLconf
    1. Import the include() function: from django.urls import include, path
    2. Add a URL to urlpatterns:  path('blog/', include('blog.urls'))
"""
from django.contrib import admin
from django.urls import path
from crm_inmo.views import dashboard, marcar_cuota_pagada, operacion_detalle, cliente_detalle, registrar_deposito_view, exportar_operaciones_csv, agregar_entrega, exportar_cliente_csv, generar_cuotas_view

urlpatterns = [
    path('admin/', admin.site.urls),
     path('', dashboard, name='dashboard'),
    path('cuota/<int:cuota_id>/marcar_pagada/', marcar_cuota_pagada, name='marcar_cuota_pagada'),
    path('operacion/<int:op_id>/', operacion_detalle, name='operacion_detalle'),
    path('operacion/<int:op_id>/entrega/', agregar_entrega, name='agregar_entrega'),  # <-- nuevo
    path('clientes/<int:cliente_id>/', cliente_detalle, name='cliente_detalle'),
    path('exportar/operaciones.csv', exportar_operaciones_csv, name='exportar_operaciones_csv'),
    path('clientes/<int:cliente_id>/export.csv', exportar_cliente_csv, name='exportar_cliente_csv'),
    path('operacion/<int:op_id>/registrar-deposito/', registrar_deposito_view, name='registrar_deposito'),
    # Botón manual para generar cuotas
    path('operacion/<int:op_id>/generar-cuotas/', generar_cuotas_view, name='generar_cuotas'),
]
