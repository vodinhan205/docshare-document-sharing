from django.contrib import admin, messages
from django.db import transaction
from django.db.models import ProtectedError
from django.http import HttpResponseRedirect
from django.urls import reverse

from .models import Comment


@admin.register(Comment)
class CommentAdmin(admin.ModelAdmin):
    list_display = ['id', 'user', 'document', 'is_visible', 'created_at']
    list_filter = ['is_visible', 'created_at']
    search_fields = ['content', 'user__username', 'document__title']
    readonly_fields = ['created_at', 'updated_at']
    ordering = ['-created_at']

    def changelist_view(self, request, extra_context=None):
        """
        Bắt ProtectedError khi bulk delete Comment có Report đang mở:
        - Bọc trong transaction.atomic() (savepoint) để rollback sạch cả LogEntry lẫn DB
          và không làm hỏng transaction ngoài.
        - Hiển thị thông báo lỗi an toàn, không lộ traceback, không báo xóa thành công.
        """
        try:
            with transaction.atomic():
                return super().changelist_view(request, extra_context=extra_context)
        except ProtectedError:
            self.message_user(
                request,
                'Không thể xóa hàng loạt vì có bình luận đang gắn với báo cáo vi phạm chưa được xử lý (Chờ xử lý / Đang xem xét). Không có bản ghi nào bị xóa.',
                level=messages.ERROR,
            )
            return HttpResponseRedirect(request.path)

    def delete_view(self, request, object_id, extra_context=None):
        try:
            with transaction.atomic():
                return super().delete_view(request, object_id, extra_context=extra_context)
        except ProtectedError:
            self.message_user(
                request,
                'Không thể xóa bình luận vì đang có báo cáo vi phạm chưa được xử lý (Chờ xử lý / Đang xem xét).',
                level=messages.ERROR,
            )
            return HttpResponseRedirect(reverse('admin:comments_comment_changelist'))
