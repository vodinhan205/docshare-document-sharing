from django.urls import path
from . import moderation_views

app_name = 'moderation'

urlpatterns = [
    path('', moderation_views.moderation_list_view, name='list'),
    path('<slug:slug>/', moderation_views.moderation_detail_view, name='detail'),
    path('<slug:slug>/approve/', moderation_views.moderation_approve_view, name='approve'),
    path('<slug:slug>/reject/', moderation_views.moderation_reject_view, name='reject'),
]
