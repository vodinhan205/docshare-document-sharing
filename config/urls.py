from django.contrib import admin
from django.urls import path, include
from django.views.generic import TemplateView
from django.conf import settings
from django.conf.urls.static import static

urlpatterns = [
    path('admin/', admin.site.urls),
    path('', TemplateView.as_view(template_name='home.html'), name='home'),
    path('accounts/', include('accounts.urls')),
    path('categories/', include('categories.urls')),
    path('documents/', include('documents.urls')),
    path('moderation/documents/', include('documents.moderation_urls')),
    path('dashboard/', include('dashboard.urls')),
    path('notifications/', include('notifications.urls')),
    path('', include('comments.urls')),
    path('', include('documents.report_urls')),
]

if settings.DEBUG:
    # CHỈ phục vụ public media (ảnh đại diện avatars) trong môi trường phát triển (DEBUG=True).
    # Tuyệt đối KHÔNG đăng ký route static() cho settings.PRIVATE_MEDIA_ROOT để bảo vệ tài liệu riêng tư.
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
