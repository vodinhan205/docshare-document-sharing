from django.urls import path
from . import views

app_name = 'documents'

urlpatterns = [
    path('', views.document_public_list_view, name='public_list'),
    path('search/', views.document_search_view, name='search'),
    path('upload/', views.document_upload_view, name='upload'),
    path('my/', views.my_documents_view, name='my_list'),
    path('<slug:slug>/', views.document_detail_view, name='detail'),
    path('<slug:slug>/download/', views.document_download_view, name='download'),
    path('<slug:slug>/favorite/add/', views.favorite_add_view, name='favorite_add'),
    path('<slug:slug>/favorite/remove/', views.favorite_remove_view, name='favorite_remove'),
    path('<slug:slug>/rating/add/', views.rating_submit_view, name='rating_add'),
    path('<slug:slug>/rating/update/', views.rating_submit_view, name='rating_update'),
    path('<slug:slug>/rating/delete/', views.rating_delete_view, name='rating_delete'),
    path('<slug:slug>/edit/', views.document_edit_view, name='edit'),
    path('<slug:slug>/delete/', views.document_delete_view, name='delete'),
]
