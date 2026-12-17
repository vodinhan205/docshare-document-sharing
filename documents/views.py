from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db import IntegrityError, transaction
from django.db.models import Avg, Count, F, ProtectedError, Q
from django.http import FileResponse, HttpResponseBadRequest
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from categories.models import Category
from comments.forms import CommentForm
from comments.models import Comment
from comments.views import can_moderate_comments
from .forms import DocumentEditForm, DocumentUploadForm, RatingForm
from .models import Document, Download, Favorite, Rating
from .permissions import can_download_document, can_view_document
from .utils import ALLOWED_DOCUMENT_EXTENSIONS, normalize_extension, sanitize_original_filename
from .validators import get_verified_mime_type

SIGNIFICANT_CONTENT_FIELDS = frozenset({'title', 'description', 'category', 'visibility', 'file'})

PUBLIC_SORT_OPTIONS = {
    'newest': ('-created_at', 'Mới nhất'),
    'oldest': ('created_at', 'Cũ nhất'),
    'title': ('title', 'Tiêu đề A-Z'),
    'downloads': ('-downloads_count', 'Tải nhiều nhất'),
}


def _safe_delete_storage_file(storage, file_name: str):
    """Xóa tệp vật lý an toàn trong storage, bỏ qua nếu tên tệp rỗng hoặc không tồn tại."""
    if not file_name:
        return
    try:
        if storage.exists(file_name):
            storage.delete(file_name)
    except Exception:
        pass


def _filter_public_documents(request):
    """
    Lọc và sắp xếp tài liệu công khai (chỉ status=APPROVED và visibility=PUBLIC).
    Kiểm tra và chuẩn hóa chặt chẽ mọi tham số GET để chống truy vấn ORM bất hợp lệ.
    """
    qs = (
        Document.objects.filter(
            status=Document.Status.APPROVED,
            visibility=Document.Visibility.PUBLIC
        )
        .select_related('category', 'uploader')
        .annotate(
            avg_rating=Avg('ratings__score'),
            rating_count=Count('ratings', distinct=True),
        )
    )

    q = request.GET.get('q', '').strip()[:100]
    if q:
        qs = qs.filter(
            Q(title__icontains=q)
            | Q(description__icontains=q)
            | Q(original_filename__icontains=q)
        )

    cat_slug = request.GET.get('category', '').strip()
    active_categories = Category.objects.filter(is_active=True).order_by('name')
    selected_category = ''
    if cat_slug and active_categories.filter(slug=cat_slug).exists():
        qs = qs.filter(category__slug=cat_slug, category__is_active=True)
        selected_category = cat_slug

    ext_raw = request.GET.get('ext', '').strip()
    ext = (
        normalize_extension(f'dummy{ext_raw}' if ext_raw.startswith('.') else f'dummy.{ext_raw}')
        if ext_raw else ''
    )
    selected_ext = ''
    if ext in ALLOWED_DOCUMENT_EXTENSIONS:
        qs = qs.filter(file_extension=ext)
        selected_ext = ext

    sort_key = request.GET.get('sort', 'newest').strip().lower()
    if sort_key not in PUBLIC_SORT_OPTIONS:
        sort_key = 'newest'
    order_by_field = PUBLIC_SORT_OPTIONS[sort_key][0]
    qs = qs.order_by(order_by_field)

    paginator = Paginator(qs, 12)
    page_obj = paginator.get_page(request.GET.get('page'))
    page_docs = list(page_obj.object_list)

    favorited_doc_ids = set()
    if request.user.is_authenticated and page_docs:
        page_doc_ids = [doc.pk for doc in page_docs]
        favorited_doc_ids = set(
            Favorite.objects.filter(
                user=request.user,
                document_id__in=page_doc_ids,
            ).values_list('document_id', flat=True)
        )

    return {
        'page_obj': page_obj,
        'documents': page_docs,
        'favorited_doc_ids': favorited_doc_ids,
        'query': q,
        'selected_category': selected_category,
        'selected_ext': selected_ext,
        'selected_sort': sort_key,
        'categories': active_categories,
        'allowed_extensions': sorted(ALLOWED_DOCUMENT_EXTENSIONS),
        'sort_options': PUBLIC_SORT_OPTIONS,
    }


def document_public_list_view(request):
    """
    Danh sách tài liệu công khai đã phê duyệt với bộ lọc và phân trang.
    """
    context = _filter_public_documents(request)
    return render(request, 'documents/document_list_public.html', context)


def document_search_view(request):
    """
    Trang tìm kiếm tài liệu công khai (chỉ tìm trong tài liệu Public + Approved).
    """
    context = _filter_public_documents(request)
    return render(request, 'documents/document_search.html', context)


@login_required
def document_upload_view(request):
    """
    Xử lý tải lên tài liệu mới vào PrivateDocumentStorage.
    """
    if request.method == 'POST':
        form = DocumentUploadForm(request.POST, request.FILES)
        if form.is_valid():
            uploaded_file = form.cleaned_data['file']
            doc = form.save(commit=False)
            doc.uploader = request.user
            doc.status = Document.Status.PENDING
            doc.original_filename = sanitize_original_filename(uploaded_file.name)
            doc.file_size = uploaded_file.size
            doc.file_extension = normalize_extension(uploaded_file.name)
            doc.mime_type = get_verified_mime_type(doc.file_extension)

            try:
                with transaction.atomic():
                    doc.save()
                messages.success(
                    request,
                    f'Tải lên tài liệu "{doc.title}" thành công! Tài liệu đang ở trạng thái Chờ duyệt.'
                )
                return redirect('documents:my_list')
            except Exception:
                if doc.file and doc.file.name:
                    _safe_delete_storage_file(doc.file.storage, doc.file.name)
                messages.error(request, 'Đã xảy ra lỗi khi lưu tài liệu. Vui lòng thử lại.')
        else:
            messages.error(request, 'Tải lên tài liệu không thành công. Vui lòng kiểm tra lại thông tin bên dưới.')
    else:
        form = DocumentUploadForm()

    return render(request, 'documents/document_upload.html', {'form': form})


@login_required
def my_documents_view(request):
    """
    Hiển thị danh sách tài liệu do chính người dùng hiện tại tải lên (có phân trang 15/trang).
    """
    qs = (
        Document.objects.filter(uploader=request.user)
        .select_related('category')
        .order_by('-created_at')
    )
    paginator = Paginator(qs, 15)
    page_obj = paginator.get_page(request.GET.get('page'))
    return render(request, 'documents/document_list_mine.html', {
        'page_obj': page_obj,
        'documents': page_obj.object_list,
    })


def document_detail_view(request, slug):
    """
    Hiển thị trang chi tiết metadata của tài liệu và nút tải xuống nếu người xem có quyền.
    """
    doc = get_object_or_404(
        Document.objects.select_related('category', 'uploader', 'reviewed_by'),
        slug=slug
    )
    if not can_view_document(request.user, doc):
        raise PermissionDenied('Bạn không có quyền xem thông tin tài liệu này.')

    is_owner = request.user.is_authenticated and doc.uploader_id == request.user.id
    if request.method == 'GET' and not is_owner:
        Document.objects.filter(pk=doc.pk).update(views_count=F('views_count') + 1)
        doc.views_count += 1
    can_download = can_download_document(request.user, doc)
    can_favorite = (doc.status == Document.Status.APPROVED and doc.visibility == Document.Visibility.PUBLIC)
    is_favorited = (
        request.user.is_authenticated
        and can_favorite
        and Favorite.objects.filter(user=request.user, document=doc).exists()
    )

    can_comment = can_favorite
    can_moderate_comment = can_moderate_comments(request.user)
    comments_page = None
    comment_form = None
    rating_stats = None
    user_rating = None
    can_user_rate = False
    if can_comment:
        comments_qs = Comment.objects.filter(document=doc).select_related('user').order_by('-created_at')
        if not can_moderate_comment:
            comments_qs = comments_qs.filter(is_visible=True)
        comments_paginator = Paginator(comments_qs, 20)
        comments_page = comments_paginator.get_page(request.GET.get('cpage'))
        if request.user.is_authenticated:
            comment_form = CommentForm()

        # Tính toán điểm đánh giá trung bình, tổng số lượt và phân bổ 1-5 sao bằng ORM aggregate
        agg = doc.ratings.aggregate(avg_score=Avg('score'), total_count=Count('id'))
        dist_raw = doc.ratings.values('score').annotate(count=Count('id'))
        dist_map = {row['score']: row['count'] for row in dist_raw}
        rating_stats = {
            'average': round(agg['avg_score'], 1) if agg['avg_score'] is not None else None,
            'count': agg['total_count'] or 0,
            'distribution': [(s, dist_map.get(s, 0)) for s in range(5, 0, -1)],
        }
        if request.user.is_authenticated and not is_owner:
            can_user_rate = True
            user_rating = Rating.objects.filter(user=request.user, document=doc).first()

    return render(request, 'documents/document_detail.html', {
        'document': doc,
        'is_owner': is_owner,
        'can_download': can_download,
        'can_favorite': can_favorite,
        'is_favorited': is_favorited,
        'can_comment': can_comment,
        'can_moderate_comment': can_moderate_comment,
        'comments_page': comments_page,
        'comment_form': comment_form,
        'rating_stats': rating_stats,
        'user_rating': user_rating,
        'can_user_rate': can_user_rate,
    })


def document_download_view(request, slug):
    """
    Protected Download View:
    - Kiểm tra quyền tải xuống server-side (Guest chỉ tải được Public + Approved).
    - Mở luồng tệp trực tiếp từ PrivateDocumentStorage bằng FileResponse (không nạp hết vào RAM).
    - Ghi nhận bản ghi Download (user=NULL nếu Guest) và tăng downloads_count bằng F() expression.
    - Trả về header an toàn: Content-Disposition: attachment, X-Content-Type-Options: nosniff.
    """
    doc = get_object_or_404(Document, slug=slug)
    if not can_download_document(request.user, doc):
        raise PermissionDenied('Bạn không có quyền tải xuống tài liệu này.')

    if not doc.file or not doc.file.name or not doc.file.storage.exists(doc.file.name):
        return render(
            request,
            'documents/document_download_error.html',
            {'document': doc, 'error_message': 'Tệp tài liệu không tồn tại hoặc đã bị gỡ khỏi hệ thống.'},
            status=404
        )

    try:
        file_handle = doc.file.storage.open(doc.file.name, 'rb')
    except OSError:
        return render(
            request,
            'documents/document_download_error.html',
            {'document': doc, 'error_message': 'Không thể mở tệp tài liệu để tải xuống. Vui lòng thử lại sau.'},
            status=500
        )

    try:
        with transaction.atomic():
            Download.objects.create(
                document=doc,
                user=request.user if request.user.is_authenticated else None
            )
            Document.objects.filter(pk=doc.pk).update(downloads_count=F('downloads_count') + 1)
    except Exception:
        file_handle.close()
        raise

    safe_filename = sanitize_original_filename(doc.original_filename or f'{doc.slug}{doc.file_extension}')
    response = FileResponse(
        file_handle,
        as_attachment=True,
        filename=safe_filename,
        content_type=doc.mime_type or 'application/octet-stream'
    )
    response['X-Content-Type-Options'] = 'nosniff'
    response['Cache-Control'] = 'private, no-store, max-age=0'
    return response


@login_required
def document_edit_view(request, slug):
    """
    Chỉnh sửa thông tin tài liệu của chính người tải lên.
    Nếu có bất kỳ thay đổi nội dung quan trọng (title, description, category, visibility, file):
    - Chuyển status về 'pending' và xóa rejection_reason, reviewed_by, reviewed_at.
    """
    doc = get_object_or_404(Document, slug=slug)
    if doc.uploader_id != request.user.id:
        raise PermissionDenied('Bạn chỉ có quyền chỉnh sửa tài liệu do chính mình tải lên.')

    old_file_name = doc.file.name
    old_storage = doc.file.storage

    if request.method == 'POST':
        form = DocumentEditForm(request.POST, request.FILES, instance=doc)
        if form.is_valid():
            new_uploaded_file = request.FILES.get('file')
            changed_fields = set(form.changed_data)
            has_significant_change = bool(new_uploaded_file) or bool(SIGNIFICANT_CONTENT_FIELDS.intersection(changed_fields))

            updated_doc = form.save(commit=False)

            if new_uploaded_file:
                updated_doc.original_filename = sanitize_original_filename(new_uploaded_file.name)
                updated_doc.file_size = new_uploaded_file.size
                updated_doc.file_extension = normalize_extension(new_uploaded_file.name)
                updated_doc.mime_type = get_verified_mime_type(updated_doc.file_extension)

            if has_significant_change:
                updated_doc.status = Document.Status.PENDING
                updated_doc.rejection_reason = ''
                updated_doc.reviewed_by = None
                updated_doc.reviewed_at = None

            try:
                with transaction.atomic():
                    updated_doc.save()
                    if new_uploaded_file and old_file_name and updated_doc.file.name != old_file_name:
                        transaction.on_commit(
                            lambda: _safe_delete_storage_file(old_storage, old_file_name)
                        )
                messages.success(request, f'Đã cập nhật tài liệu "{updated_doc.title}" thành công!')
                return redirect('documents:detail', slug=updated_doc.slug)
            except Exception:
                if new_uploaded_file and updated_doc.file and updated_doc.file.name != old_file_name:
                    _safe_delete_storage_file(updated_doc.file.storage, updated_doc.file.name)
                messages.error(request, 'Không thể cập nhật tài liệu. Vui lòng thử lại.')
        else:
            messages.error(request, 'Cập nhật không thành công. Vui lòng kiểm tra lại thông tin.')
    else:
        form = DocumentEditForm(instance=doc)

    return render(request, 'documents/document_edit.html', {
        'form': form,
        'document': doc,
    })


@login_required
def document_delete_view(request, slug):
    """
    Xóa tài liệu của chính người tải lên.
    """
    doc = get_object_or_404(Document, slug=slug)
    if doc.uploader_id != request.user.id:
        raise PermissionDenied('Bạn chỉ có quyền xóa tài liệu do chính mình tải lên.')

    if request.method == 'POST':
        title = doc.title
        storage = doc.file.storage
        file_name = doc.file.name

        try:
            with transaction.atomic():
                doc.delete()
                transaction.on_commit(lambda: _safe_delete_storage_file(storage, file_name))
        except ProtectedError:
            messages.error(
                request,
                'Không thể xóa tài liệu vì đang có báo cáo vi phạm chưa được xử lý xong.'
            )
            return render(request, 'documents/document_confirm_delete.html', {'document': doc}, status=409)

        messages.success(request, f'Đã xóa tài liệu "{title}" thành công.')
        return redirect('documents:my_list')

    return render(request, 'documents/document_confirm_delete.html', {'document': doc})


def _safe_favorite_redirect(request, slug: str):
    """Chuyển hướng an toàn về tham số next hợp lệ hoặc trang chi tiết tài liệu."""
    next_url = request.POST.get('next', '').strip()
    if next_url and url_has_allowed_host_and_scheme(
        url=next_url,
        allowed_hosts={request.get_host()},
        require_https=request.is_secure()
    ):
        return redirect(next_url)
    return redirect('documents:detail', slug=slug)


@login_required
@require_POST
def favorite_add_view(request, slug):
    """
    Thêm tài liệu Public + Approved vào danh sách yêu thích của request.user.
    - Yêu cầu POST + CSRF và đã đăng nhập.
    - Xử lý idempotent với get_or_create() và bắt IntegrityError nếu có truy cập đồng thời.
    """
    doc = get_object_or_404(Document, slug=slug)
    if not (doc.status == Document.Status.APPROVED and doc.visibility == Document.Visibility.PUBLIC):
        raise PermissionDenied('Chỉ có thể yêu thích tài liệu công khai đã được phê duyệt.')

    try:
        with transaction.atomic():
            _, created = Favorite.objects.get_or_create(user=request.user, document=doc)
    except IntegrityError:
        created = False

    if created:
        messages.success(request, f'Đã thêm "{doc.title}" vào danh sách yêu thích.')
    else:
        messages.info(request, f'Tài liệu "{doc.title}" đã có trong danh sách yêu thích của bạn.')

    return _safe_favorite_redirect(request, doc.slug)


@login_required
@require_POST
def favorite_remove_view(request, slug):
    """
    Xóa tài liệu khỏi danh sách yêu thích của request.user.
    - Yêu cầu POST + CSRF và đã đăng nhập.
    - An toàn nếu bản ghi yêu thích không tồn tại; chỉ xóa bản ghi thuộc request.user.
    """
    doc = get_object_or_404(Document, slug=slug)
    deleted_count, _ = Favorite.objects.filter(user=request.user, document=doc).delete()

    if deleted_count > 0:
        messages.info(request, f'Đã xóa "{doc.title}" khỏi danh sách yêu thích.')

    return _safe_favorite_redirect(request, doc.slug)


@login_required
@require_POST
def rating_submit_view(request, slug):
    """
    Gửi mới hoặc cập nhật đánh giá (1-5 sao) của request.user cho tài liệu Public + Approved.
    - Yêu cầu đăng nhập, POST + CSRF.
    - Chặn đánh giá tài liệu bị giới hạn hoặc tài liệu do chính mình tải lên.
    - Sử dụng update_or_create() trong transaction.atomic() kết hợp bắt IntegrityError.
    """
    doc = get_object_or_404(Document, slug=slug)
    if not (doc.status == Document.Status.APPROVED and doc.visibility == Document.Visibility.PUBLIC):
        raise PermissionDenied('Chỉ có thể đánh giá tài liệu công khai đã được phê duyệt.')

    if doc.uploader_id == request.user.id:
        raise PermissionDenied('Bạn không thể tự đánh giá tài liệu do chính mình tải lên.')

    form = RatingForm(request.POST)
    if not form.is_valid():
        return HttpResponseBadRequest('Điểm đánh giá không hợp lệ. Vui lòng chọn số nguyên từ 1 đến 5.')

    score = form.cleaned_data['score']
    try:
        with transaction.atomic():
            _, created = Rating.objects.update_or_create(
                user=request.user,
                document=doc,
                defaults={'score': score}
            )
    except IntegrityError:
        Rating.objects.filter(user=request.user, document=doc).update(score=score)
        created = False

    if created:
        messages.success(request, f'Đã gửi đánh giá {score}/5 sao cho tài liệu "{doc.title}".')
    else:
        messages.success(request, f'Đã cập nhật đánh giá của bạn thành {score}/5 sao.')

    return redirect('documents:detail', slug=doc.slug)


@login_required
@require_POST
def rating_delete_view(request, slug):
    """
    Xóa đánh giá của chính request.user trên tài liệu.
    """
    doc = get_object_or_404(Document, slug=slug)
    deleted_count, _ = Rating.objects.filter(user=request.user, document=doc).delete()
    if deleted_count > 0:
        messages.info(request, 'Đã xóa đánh giá của bạn.')
    return redirect('documents:detail', slug=doc.slug)


