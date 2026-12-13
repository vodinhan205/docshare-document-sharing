from datetime import datetime, time, timedelta

from django.contrib.auth import get_user_model
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db import connection
from django.db.models import Avg, Count, DateField, F, Func, Q, Value
from django.db.models.functions import TruncDate
from django.shortcuts import render
from django.utils import timezone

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
