from django.db.models import Q
from .models import Document


def can_view_document(user, doc: Document) -> bool:
    """
    Hàm phân quyền dùng chung để kiểm tra quyền xem tài liệu phía server:
    - Public + Approved: Guest và mọi User đều được xem.
    - Tài liệu bị giới hạn (Private, Pending, Rejected):
      + Uploader được xem tài liệu của chính mình.
      + Người dùng có permission 'documents.can_view_restricted_document' được xem.
      + Superuser có toàn quyền theo cơ chế Django.
    Không sử dụng tên Group để cấp quyền trực tiếp.
    """
    if doc.status == Document.Status.APPROVED and doc.visibility == Document.Visibility.PUBLIC:
        return True

    if not user or not user.is_authenticated:
        return False

    if doc.uploader_id == user.id:
        return True

    if user.is_superuser or user.has_perm('documents.can_view_restricted_document'):
        return True

    return False


def can_download_document(user, doc: Document) -> bool:
    """
    Kiểm tra quyền tải xuống tài liệu phía server:
    - Public + Approved: Guest và mọi User đều được tải.
    - Private + Approved hoặc Pending/Rejected:
      + Chỉ Uploader, hoặc người dùng có permission 'documents.can_download_restricted_document',
        hoặc Superuser được phép tải.
    """
    if doc.status == Document.Status.APPROVED and doc.visibility == Document.Visibility.PUBLIC:
        return True

    if not user or not user.is_authenticated:
        return False

    if doc.uploader_id == user.id:
        return True

    if user.is_superuser or user.has_perm('documents.can_download_restricted_document'):
        return True

    return False


def can_moderate_documents(user) -> bool:
    """
    Kiểm tra quyền truy cập hàng đợi và thao tác kiểm duyệt tài liệu.
    Yêu cầu permission 'documents.can_moderate_document' hoặc Superuser.
    """
    return bool(
        user
        and user.is_authenticated
        and (user.is_superuser or user.has_perm('documents.can_moderate_document'))
    )


def can_manage_reports(user) -> bool:
    """
    Kiểm tra quyền xem và xử lý báo cáo vi phạm.
    Yêu cầu permission 'documents.can_manage_report' hoặc Superuser.
    """
    return bool(
        user
        and user.is_authenticated
        and (user.is_superuser or user.has_perm('documents.can_manage_report'))
    )


def get_visible_documents_queryset(user, base_queryset=None):
    """
    Lọc QuerySet tài liệu theo đúng quy tắc phân quyền của can_view_document.
    Dùng chung cho Category Detail và các danh sách tài liệu.
    """
    qs = base_queryset if base_queryset is not None else Document.objects.all()

    if user and user.is_authenticated:
        if user.is_superuser or user.has_perm('documents.can_view_restricted_document'):
            return qs
        return qs.filter(
            Q(status=Document.Status.APPROVED, visibility=Document.Visibility.PUBLIC)
            | Q(uploader=user)
        )

    return qs.filter(status=Document.Status.APPROVED, visibility=Document.Visibility.PUBLIC)
