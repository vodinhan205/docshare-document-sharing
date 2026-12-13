from django.urls import path
from . import report_views

app_name = 'reports'

urlpatterns = [
    path('documents/<slug:slug>/report/', report_views.report_document_view, name='report_document'),
    path('comments/<int:pk>/report/', report_views.report_comment_view, name='report_comment'),
    path('moderation/reports/', report_views.report_moderation_list_view, name='list'),
    path('moderation/reports/<int:pk>/', report_views.report_moderation_detail_view, name='detail'),
    path('moderation/reports/<int:pk>/update/', report_views.report_moderation_update_view, name='update'),
]
