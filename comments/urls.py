from django.urls import path
from . import views

app_name = 'comments'

urlpatterns = [
    path('documents/<slug:slug>/comments/create/', views.comment_create_view, name='create'),
    path('comments/<int:pk>/edit/', views.comment_edit_view, name='edit'),
    path('comments/<int:pk>/delete/', views.comment_delete_view, name='delete'),
    path('comments/<int:pk>/hide/', views.comment_hide_view, name='hide'),
    path('comments/<int:pk>/restore/', views.comment_restore_view, name='restore'),
]
