from django.urls import path

from . import views

app_name = 'dashboard'

urlpatterns = [
    path('admin/', views.admin_dashboard_view, name='admin'),
    path('moderator/', views.moderator_dashboard_view, name='moderator'),
]
