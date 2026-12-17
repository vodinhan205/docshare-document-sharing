from datetime import datetime, time, timedelta

from django.contrib.auth import get_user_model
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db import connection
from django.db.models import (
    Avg,
    Count,
    DateField,
    F,
    Func,
    IntegerField,
    OuterRef,
    Q,
    Subquery,
    Sum,
    Value,
)
from django.db.models.functions import Coalesce, TruncDate
from django.shortcuts import render
from django.utils import timezone
from django.views.decorators.http import require_GET

from categories.models import Category
from comments.models import Comment
from documents.models import Document, Download, Favorite, Rating, Report
from .permissions import can_view_admin_dashboard, can_view_moderator_dashboard

User = get_user_model()


def _current_tz_offset_str() -> str:
    """Trả về chuỗi lệch múi giờ hiện tại dạng '+07:00' cho MySQL CONVERT_TZ."""
    offset = timezone.localtime(timezone.now()).utcoffset() or timedelta(0)
    total_minutes = int(offset.total_seconds() // 60)
    sign = '+' if total_minutes >= 0 else '-'
    hours, minutes = divmod(abs(total_minutes), 60)
    return f'{sign}{hours:02d}:{minutes:02d}'


def _local_date_expr(field_name: str):
    """
    Nhóm theo ngày theo múi giờ cài đặt (TIME_ZONE = Asia/Ho_Chi_Minh).
    Trên MySQL 8.4 (khi chưa nạp bảng tên múi giờ mysql.time_zone_name trên Windows),
    sử dụng offset tường minh '+00:00' -> '+07:00' thay vì tên vùng để tránh CONVERT_TZ trả NULL.
    """
    if connection.vendor == 'mysql':
        tz_offset = _current_tz_offset_str()
        return Func(
            Func(F(field_name), Value('+00:00'), Value(tz_offset), function='CONVERT_TZ'),
            function='DATE',
            output_field=DateField(),
        )
    return TruncDate(field_name, tzinfo=timezone.get_current_timezone())


def _build_last_30_days_series(queryset, date_field: str):
    """
    Tổng hợp số lượng bản ghi theo từng ngày trong 30 ngày gần nhất (bao gồm hôm nay).
    Trả về (labels_iso, labels_display, counts, daily_map).
    """
    tz = timezone.get_current_timezone()
    today_local = timezone.localdate()
    start_date = today_local - timedelta(days=29)
    start_dt = timezone.make_aware(datetime.combine(start_date, time.min), tz)

    rows = (
        queryset.filter(**{f'{date_field}__gte': start_dt})
        .annotate(day=_local_date_expr(date_field))
        .values('day')
        .annotate(total=Count('id'))
        .order_by('day')
    )
    daily_map = {row['day']: row['total'] for row in rows if row['day'] is not None}

    labels_iso = []
    labels_display = []
    counts = []
    for i in range(30):
        day = start_date + timedelta(days=i)
        labels_iso.append(day.isoformat())
        labels_display.append(day.strftime('%d/%m'))
        counts.append(daily_map.get(day, 0))

    return labels_iso, labels_display, counts, daily_map


@login_required
def admin_dashboard_view(request):
    """
    Admin Dashboard thống kê toàn hệ thống từ dữ liệu MySQL thực tế.
    Chỉ cấp quyền truy cập khi user có permission `dashboard.view_admin_dashboard` hoặc Superuser.
    """
    if not can_view_admin_dashboard(request.user):
        raise PermissionDenied('Bạn không có quyền truy cập Admin Dashboard.')

    user_stats = User.objects.aggregate(
        total_users=Count('id'),
        active_users=Count('id', filter=Q(is_active=True)),
        inactive_users=Count('id', filter=Q(is_active=False)),
    )

    doc_stats = Document.objects.aggregate(
        total_documents=Count('id'),
        pending_documents=Count('id', filter=Q(status=Document.Status.PENDING)),
        approved_documents=Count('id', filter=Q(status=Document.Status.APPROVED)),
        rejected_documents=Count('id', filter=Q(status=Document.Status.REJECTED)),
    )

    total_downloads = Download.objects.count()
    total_favorites = Favorite.objects.count()
    total_comments = Comment.objects.count()

    rating_stats = Rating.objects.aggregate(
        total_ratings=Count('id'),
        avg_public_rating=Avg(
            'score',
            filter=Q(
                document__status=Document.Status.APPROVED,
                document__visibility=Document.Visibility.PUBLIC,
            ),
        ),
    )

    report_stats = Report.objects.aggregate(
        total_reports=Count('id'),
        pending_reports=Count('id', filter=Q(status=Report.Status.PENDING)),
        reviewing_reports=Count('id', filter=Q(status=Report.Status.REVIEWING)),
        resolved_reports=Count('id', filter=Q(status=Report.Status.RESOLVED)),
        dismissed_reports=Count('id', filter=Q(status=Report.Status.DISMISSED)),
    )

    upload_iso, upload_labels, upload_counts, upload_daily_map = _build_last_30_days_series(
        Document.objects.all(), 'created_at'
    )
    download_iso, download_labels, download_counts, download_daily_map = _build_last_30_days_series(
        Download.objects.all(), 'downloaded_at'
    )

    category_stats = list(
        Category.objects.annotate(doc_count=Count('documents'))
        .values('id', 'name', 'slug', 'is_active', 'doc_count')
        .order_by('-doc_count', 'name')
    )

    status_labels = ['Chờ duyệt', 'Đã duyệt', 'Từ chối']
    status_counts = [
        doc_stats['pending_documents'] or 0,
        doc_stats['approved_documents'] or 0,
        doc_stats['rejected_documents'] or 0,
    ]

    chart_data = {
        'uploads_30d': {
            'iso_dates': upload_iso,
            'labels': upload_labels,
            'counts': upload_counts,
        },
        'downloads_30d': {
            'iso_dates': download_iso,
            'labels': download_labels,
            'counts': download_counts,
        },
        'categories': {
            'labels': [c['name'] for c in category_stats],
            'counts': [c['doc_count'] for c in category_stats],
        },
        'moderation_status': {
            'labels': status_labels,
            'counts': status_counts,
        },
    }

    recent_documents = (
        Document.objects.select_related('category', 'uploader')
        .order_by('-created_at')[:5]
    )
    recent_reports = (
        Report.objects.select_related('reporter', 'document', 'comment')
        .order_by('-created_at')[:5]
    )

    avg_public_rating = rating_stats['avg_public_rating']

    return render(request, 'dashboard/admin_dashboard.html', {
        'kpi': {
            'total_users': user_stats['total_users'] or 0,
            'active_users': user_stats['active_users'] or 0,
            'inactive_users': user_stats['inactive_users'] or 0,
            'total_documents': doc_stats['total_documents'] or 0,
            'pending_documents': doc_stats['pending_documents'] or 0,
            'approved_documents': doc_stats['approved_documents'] or 0,
            'rejected_documents': doc_stats['rejected_documents'] or 0,
            'total_downloads': total_downloads,
            'total_favorites': total_favorites,
            'total_comments': total_comments,
            'total_ratings': rating_stats['total_ratings'] or 0,
            'avg_public_rating': round(float(avg_public_rating), 2) if avg_public_rating is not None else None,
            'total_reports': report_stats['total_reports'] or 0,
            'pending_reports': report_stats['pending_reports'] or 0,
            'reviewing_reports': report_stats['reviewing_reports'] or 0,
            'resolved_reports': report_stats['resolved_reports'] or 0,
            'dismissed_reports': report_stats['dismissed_reports'] or 0,
        },
        'category_stats': category_stats,
        'chart_data': chart_data,
        'uploads_30d_total': sum(upload_counts),
        'downloads_30d_total': sum(download_counts),
        'upload_daily_map': {k.isoformat(): v for k, v in upload_daily_map.items()},
        'download_daily_map': {k.isoformat(): v for k, v in download_daily_map.items()},
        'recent_documents': recent_documents,
        'recent_reports': recent_reports,
    })


@login_required
def moderator_dashboard_view(request):
    """
    Moderator Dashboard tập trung vào các hàng đợi kiểm duyệt nội dung.
    Chỉ cấp quyền truy cập khi user có permission `dashboard.view_moderator_dashboard` hoặc Superuser.
    Không hiển thị dữ liệu thống kê quản trị người dùng thuộc phạm vi Admin Dashboard.
    """
    if not can_view_moderator_dashboard(request.user):
        raise PermissionDenied('Bạn không có quyền truy cập Moderator Dashboard.')

    pending_docs_qs = (
        Document.objects.filter(status=Document.Status.PENDING)
        .select_related('category', 'uploader')
        .order_by('-created_at')
    )
    pending_reports_qs = (
        Report.objects.filter(status=Report.Status.PENDING)
        .select_related('reporter', 'document', 'comment', 'comment__document')
        .order_by('-created_at')
    )
    reviewing_reports_qs = (
        Report.objects.filter(status=Report.Status.REVIEWING)
        .select_related('reporter', 'document', 'comment', 'comment__document', 'reviewed_by')
        .order_by('-updated_at')
    )
    hidden_comments_qs = (
        Comment.objects.filter(is_visible=False)
        .select_related('user', 'document')
        .order_by('-updated_at')
    )

    pending_documents_page = Paginator(pending_docs_qs, 10).get_page(request.GET.get('doc_page'))
    pending_reports_page = Paginator(pending_reports_qs, 10).get_page(request.GET.get('rep_page'))
    reviewing_reports_page = Paginator(reviewing_reports_qs, 10).get_page(request.GET.get('rev_page'))
    hidden_comments_page = Paginator(hidden_comments_qs, 10).get_page(request.GET.get('cmt_page'))

    recent_moderated_documents = (
        Document.objects.filter(
            status__in=[Document.Status.APPROVED, Document.Status.REJECTED],
            reviewed_at__isnull=False,
        )
        .select_related('category', 'uploader', 'reviewed_by')
        .order_by('-reviewed_at')[:10]
    )
    recent_resolved_reports = (
        Report.objects.filter(
            status__in=[Report.Status.RESOLVED, Report.Status.DISMISSED],
            reviewed_at__isnull=False,
        )
        .select_related('reporter', 'document', 'comment', 'reviewed_by')
        .order_by('-reviewed_at')[:10]
    )

    return render(request, 'dashboard/moderator_dashboard.html', {
        'summary': {
            'pending_documents_count': pending_documents_page.paginator.count,
            'pending_reports_count': pending_reports_page.paginator.count,
            'reviewing_reports_count': reviewing_reports_page.paginator.count,
            'hidden_comments_count': hidden_comments_page.paginator.count,
        },
        'pending_documents_page': pending_documents_page,
        'pending_reports_page': pending_reports_page,
        'reviewing_reports_page': reviewing_reports_page,
        'hidden_comments_page': hidden_comments_page,
        'recent_moderated_documents': recent_moderated_documents,
        'recent_resolved_reports': recent_resolved_reports,
    })


PERSONAL_STATS_SORT_OPTIONS = {
    'views': ('views_count', 'Lượt xem'),
    'favorites': ('favorites_count', 'Yêu thích hiện tại'),
    'comments': ('visible_comments_count', 'Bình luận hiển thị'),
    'ratings': ('ratings_count', 'Lượt đánh giá'),
    'interactions': ('total_interactions', 'Tổng tương tác'),
    'downloads': ('downloads_log_count', 'Lượt tải xuống'),
    'newest': ('created_at', 'Ngày tải lên'),
}


def _doc_count_subquery(model_cls, **extra_filters):
    """
    Correlated scalar subquery đếm bản ghi liên kết theo từng Document trên MySQL 8.4.
    Tránh nhân bản dòng (Cartesian multiplication) khi kết hợp nhiều quan hệ 1-N
    và không dùng __in với QuerySet có LIMIT.
    """
    qs = model_cls.objects.filter(document_id=OuterRef('pk'), **extra_filters).order_by()
    return Coalesce(
        Subquery(
            qs.values('document_id').annotate(c=Count('id')).values('c')[:1],
            output_field=IntegerField(),
        ),
        Value(0),
        output_field=IntegerField(),
    )


def _short_chart_label(title: str, max_len: int = 28) -> str:
    title = (title or '').strip()
    if len(title) <= max_len:
        return title
    return f'{title[:max_len - 3]}...'


@login_required
@require_GET
def my_statistics_view(request):
    """
    Trang "Thống kê tài liệu của tôi" dành cho mọi người dùng đã đăng nhập.
    - Nguồn sở hữu duy nhất là `request.user`, tuyệt đối bỏ qua mọi tham số user_id/uploader từ client.
    - Bao gồm toàn bộ tài liệu do chính người dùng tải lên (Public, Private, Pending, Approved, Rejected).
    - Không sử dụng dữ liệu bình luận chi tiết hay dữ liệu người dùng khác.
    """
    user_docs_qs = Document.objects.filter(uploader=request.user)

    # 1. KPI tổng quan bằng truy vấn độc lập (không join chéo nhiều bảng 1-N)
    doc_agg = user_docs_qs.aggregate(
        total_documents=Count('id'),
        total_views=Coalesce(Sum('views_count'), Value(0)),
    )
    total_documents = doc_agg['total_documents'] or 0
    total_views = doc_agg['total_views'] or 0

    total_favorites = Favorite.objects.filter(document__uploader=request.user).count()
    total_downloads = Download.objects.filter(document__uploader=request.user).count()
    total_visible_comments = Comment.objects.filter(
        document__uploader=request.user,
        is_visible=True,
    ).count()
    rating_agg = Rating.objects.filter(document__uploader=request.user).aggregate(
        total_ratings=Count('id'),
        avg_rating=Avg('score'),
    )
    total_ratings = rating_agg['total_ratings'] or 0
    avg_rating = rating_agg['avg_rating']
    total_interactions = total_favorites + total_visible_comments + total_ratings

    # 2. QuerySet chi tiết từng tài liệu kèm correlated subqueries
    sort_key = request.GET.get('sort', 'views').strip().lower()
    if sort_key not in PERSONAL_STATS_SORT_OPTIONS:
        sort_key = 'views'

    sort_dir = request.GET.get('dir', 'desc').strip().lower()
    if sort_dir not in ('asc', 'desc'):
        sort_dir = 'desc'

    sort_field = PERSONAL_STATS_SORT_OPTIONS[sort_key][0]
    if sort_dir == 'asc':
        order_fields = (sort_field, 'id')
    else:
        order_fields = (f'-{sort_field}', '-id')

    annotated_docs_qs = (
        user_docs_qs.select_related('category')
        .annotate(
            favorites_count=_doc_count_subquery(Favorite),
            visible_comments_count=_doc_count_subquery(Comment, is_visible=True),
            ratings_count=_doc_count_subquery(Rating),
            downloads_log_count=_doc_count_subquery(Download),
        )
        .annotate(
            total_interactions=F('favorites_count') + F('visible_comments_count') + F('ratings_count')
        )
    )

    ordered_docs_qs = annotated_docs_qs.order_by(*order_fields)
    paginator = Paginator(ordered_docs_qs, 10)
    page_obj = paginator.get_page(request.GET.get('page'))
    page_docs = list(page_obj.object_list)

    # 3. Bộ dữ liệu Top-10 thực tế cho biểu đồ (không bịa chuỗi thời gian cho views_count)
    top_views_docs = list(
        user_docs_qs.order_by('-views_count', '-id').only('id', 'title', 'views_count')[:10]
    )
    top_dl_fav_docs = list(
        annotated_docs_qs.order_by('-downloads_log_count', '-favorites_count', '-id')[:10]
    )
    top_inter_docs = list(
        annotated_docs_qs.order_by('-total_interactions', '-id')[:10]
    )

    chart_data = {
        'views_by_doc': {
            'labels': [_short_chart_label(d.title) for d in top_views_docs],
            'counts': [d.views_count for d in top_views_docs],
        },
        'downloads_favorites_by_doc': {
            'labels': [_short_chart_label(d.title) for d in top_dl_fav_docs],
            'downloads': [d.downloads_log_count for d in top_dl_fav_docs],
            'favorites': [d.favorites_count for d in top_dl_fav_docs],
        },
        'interactions_by_doc': {
            'labels': [_short_chart_label(d.title) for d in top_inter_docs],
            'favorites': [d.favorites_count for d in top_inter_docs],
            'comments': [d.visible_comments_count for d in top_inter_docs],
            'ratings': [d.ratings_count for d in top_inter_docs],
        },
    }

    return render(request, 'dashboard/my_statistics.html', {
        'kpi': {
            'total_documents': total_documents,
            'total_views': total_views,
            'total_interactions': total_interactions,
            'total_favorites': total_favorites,
            'total_downloads': total_downloads,
            'total_visible_comments': total_visible_comments,
            'total_ratings': total_ratings,
            'avg_rating': round(float(avg_rating), 2) if avg_rating is not None else None,
        },
        'page_obj': page_obj,
        'documents': page_docs,
        'sort_options': PERSONAL_STATS_SORT_OPTIONS,
        'selected_sort': sort_key,
        'selected_dir': sort_dir,
        'chart_data': chart_data,
    })
