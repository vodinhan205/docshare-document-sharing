from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from documents.models import Document
from documents.permissions import get_visible_documents_queryset
from .forms import CategoryForm
from .models import Category


def _require_category_admin(user, perm_codename: str):
    """
    Kiểm tra quyền quản trị danh mục phía server:
    - Superuser có toàn quyền.
    - Tài khoản phải thuộc nhóm 'Administrators' VÀ sở hữu permission tương ứng.
    - User thường và Moderators bị từ chối với HTTP 403 Forbidden.
    """
    if user.is_superuser:
        return
    is_in_admin_group = user.groups.filter(name='Administrators').exists()
    if not (is_in_admin_group and user.has_perm(f'categories.{perm_codename}')):
        raise PermissionDenied('Bạn không có quyền quản trị danh mục tài liệu.')


def category_list_view(request):
    """
    Hiển thị danh sách các danh mục đang hoạt động (is_active=True) cho công chúng.
    """
    categories = Category.objects.filter(is_active=True).annotate(
        public_docs_count=Count(
            'documents',
            filter=Q(
                documents__status=Document.Status.APPROVED,
                documents__visibility=Document.Visibility.PUBLIC
            )
        )
    )
    can_manage = request.user.is_authenticated and (
        request.user.is_superuser
        or (
            request.user.groups.filter(name='Administrators').exists()
            and request.user.has_perm('categories.view_category')
        )
    )
    return render(request, 'categories/category_list.html', {
        'categories': categories,
        'can_manage': can_manage,
    })


def category_detail_view(request, slug):
    """
    Hiển thị chi tiết danh mục đang hoạt động và các tài liệu được phép truy cập trong danh mục đó.
    Sử dụng logic phân quyền dùng chung get_visible_documents_queryset.
    """
    category = get_object_or_404(Category, slug=slug, is_active=True)
    documents = get_visible_documents_queryset(
        request.user,
        Document.objects.filter(category=category).select_related('uploader', 'category')
    )
    return render(request, 'categories/category_detail.html', {
        'category': category,
        'documents': documents,
    })


@login_required
def category_manage_view(request):
    """
    Trang quản trị danh mục dành riêng cho Administrators / Superuser.
    """
    _require_category_admin(request.user, 'view_category')
    categories = Category.objects.annotate(total_docs_count=Count('documents')).order_by('name')
    return render(request, 'categories/category_manage.html', {
        'categories': categories,
    })


@login_required
def category_create_view(request):
    """
    Tạo danh mục mới (chỉ Administrators có quyền add_category hoặc Superuser).
    """
    _require_category_admin(request.user, 'add_category')
    if request.method == 'POST':
        form = CategoryForm(request.POST)
        if form.is_valid():
            category = form.save()
            messages.success(request, f'Đã tạo danh mục "{category.name}" thành công!')
            return redirect('categories:manage')
        messages.error(request, 'Không thể tạo danh mục. Vui lòng kiểm tra lại thông tin.')
    else:
        form = CategoryForm()

    return render(request, 'categories/category_form.html', {
        'form': form,
        'is_edit': False,
    })


@login_required
def category_edit_view(request, slug):
    """
    Chỉnh sửa danh mục hiện có (chỉ Administrators có quyền change_category hoặc Superuser).
    """
    _require_category_admin(request.user, 'change_category')
    category = get_object_or_404(Category, slug=slug)
    if request.method == 'POST':
        form = CategoryForm(request.POST, instance=category)
        if form.is_valid():
            updated = form.save()
            messages.success(request, f'Đã cập nhật danh mục "{updated.name}" thành công!')
            return redirect('categories:manage')
        messages.error(request, 'Không thể cập nhật danh mục. Vui lòng kiểm tra lại thông tin.')
    else:
        form = CategoryForm(instance=category)

    return render(request, 'categories/category_form.html', {
        'form': form,
        'category': category,
        'is_edit': True,
    })


@login_required
@require_POST
def category_toggle_active_view(request, slug):
    """
    Vô hiệu hóa hoặc kích hoạt lại danh mục bằng POST + CSRF (không xóa vật lý).
    """
    _require_category_admin(request.user, 'change_category')
    category = get_object_or_404(Category, slug=slug)
    category.is_active = not category.is_active
    category.save(update_fields=['is_active', 'updated_at'])

    if category.is_active:
        messages.success(request, f'Đã kích hoạt lại danh mục "{category.name}".')
    else:
        messages.info(request, f'Đã vô hiệu hóa danh mục "{category.name}".')

    return redirect('categories:manage')
