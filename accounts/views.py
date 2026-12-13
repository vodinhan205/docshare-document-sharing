from django.contrib import messages
from django.contrib.auth import login as auth_login, logout as auth_logout, update_session_auth_hash
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.shortcuts import render, redirect
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from documents.models import Document, Download, Favorite, Report
from .forms import (
    CustomUserCreationForm,
    CustomAuthenticationForm,
    CustomUserProfileForm,
    CustomPasswordChangeForm,
)


def register_view(request):
    """
    Xử lý đăng ký tài khoản người dùng mới.
    Người dùng đã đăng nhập sẽ được chuyển hướng về trang chủ.
    """
    if request.user.is_authenticated:
        return redirect('home')

    if request.method == 'POST':
        form = CustomUserCreationForm(request.POST)
        if form.is_valid():
            user = form.save()
            messages.success(
                request,
                f'Đăng ký tài khoản thành công! Chào mừng {user.get_display_name()}. Vui lòng đăng nhập.'
            )
            return redirect('accounts:login')
        else:
            messages.error(
                request,
                'Đăng ký tài khoản không thành công. Vui lòng kiểm tra lại các thông tin bên dưới.'
            )
    else:
        form = CustomUserCreationForm()

    return render(request, 'accounts/register.html', {'form': form})


def login_view(request):
    """
    Xử lý đăng nhập tài khoản người dùng bằng username hoặc email.
    Hỗ trợ tùy chọn ghi nhớ đăng nhập (remember_me) và kiểm tra an toàn URL chuyển hướng (next).
    """
    if request.user.is_authenticated:
        return redirect('home')

    redirect_to = request.POST.get('next') or request.GET.get('next', '')

    if request.method == 'POST':
        form = CustomAuthenticationForm(request, data=request.POST)
        if form.is_valid():
            user = form.get_user()
            auth_login(request, user)

            # Xử lý tính năng Ghi nhớ đăng nhập
            if form.cleaned_data.get('remember_me'):
                # Lưu session 2 tuần (14 ngày)
                request.session.set_expiry(1209600)
            else:
                # Session hết hạn khi đóng trình duyệt
                request.session.set_expiry(0)

            messages.success(
                request,
                f'Đăng nhập thành công! Chào mừng {user.get_display_name()} quay trở lại hệ thống.'
            )

            # Kiểm tra URL chuyển hướng an toàn để chống tấn công Open Redirect
            if redirect_to and url_has_allowed_host_and_scheme(
                url=redirect_to,
                allowed_hosts={request.get_host()},
                require_https=request.is_secure()
            ):
                return redirect(redirect_to)

            return redirect('home')
        else:
            messages.error(
                request,
                'Đăng nhập không thành công. Tên đăng nhập/email hoặc mật khẩu không chính xác.'
            )
    else:
        form = CustomAuthenticationForm(request)

    context = {
        'form': form,
        'next': redirect_to,
    }
    return render(request, 'accounts/login.html', context)


@require_POST
def logout_view(request):
    """
    Xử lý đăng xuất tài khoản.
    Bắt buộc phương thức POST kèm CSRF token để đảm bảo an toàn tuyệt đối, chống CSRF logout.
    """
    if request.user.is_authenticated:
        auth_logout(request)
        messages.info(request, 'Bạn đã đăng xuất khỏi hệ thống thành công.')
    return redirect('home')


@login_required
def profile_view(request):
    """
    Hiển thị thông tin hồ sơ người dùng hiện tại, vai trò và thống kê hoạt động.
    """
    user = request.user
    user_groups = user.groups.values_list('name', flat=True)
    is_admin = user.is_superuser or ('Administrators' in user_groups)
    is_moderator = 'Moderators' in user_groups

    # Thống kê thực tế từ database:
    # - uploaded_documents: số tài liệu do người dùng này tải lên.
    # - favorite_documents: số tài liệu yêu thích hiện đang Public + Approved.
    # - downloads_received: tổng số lượt tải trên các tài liệu do người dùng này tải lên.
    # - downloads_made: số lượt tải do chính người dùng này thực hiện.
    stats = {
        'uploaded_documents': user.documents.count(),
        'favorite_documents': Favorite.objects.filter(
            user=user,
            document__status=Document.Status.APPROVED,
            document__visibility=Document.Visibility.PUBLIC,
        ).count(),
        'downloads_received': Download.objects.filter(document__uploader=user).count(),
        'downloads_made': Download.objects.filter(user=user).count(),
    }

    context = {
        'profile_user': user,
        'is_admin': is_admin,
        'is_moderator': is_moderator,
        'stats': stats,
    }
    return render(request, 'accounts/profile.html', context)


@login_required
def profile_edit_view(request):
    """
    Chỉnh sửa thông tin cá nhân: họ tên, email, bio, và ảnh đại diện (avatar).
    """
    if request.method == 'POST':
        form = CustomUserProfileForm(request.POST, request.FILES, instance=request.user)
        if form.is_valid():
            form.save()
            messages.success(request, 'Cập nhật thông tin hồ sơ cá nhân thành công!')
            return redirect('accounts:profile')
        else:
            messages.error(
                request,
                'Không thể cập nhật hồ sơ. Vui lòng kiểm tra lại các lỗi bên dưới.'
            )
    else:
        form = CustomUserProfileForm(instance=request.user)

    return render(request, 'accounts/profile_edit.html', {'form': form})


@login_required
def password_change_view(request):
    """
    Đổi mật khẩu người dùng với việc duy trì phiên đăng nhập (update_session_auth_hash).
    """
    if request.method == 'POST':
        form = CustomPasswordChangeForm(user=request.user, data=request.POST)
        if form.is_valid():
            user = form.save()
            # Giữ phiên đăng nhập không bị ngắt sau khi hash mật khẩu thay đổi
            update_session_auth_hash(request, user)
            messages.success(request, 'Đổi mật khẩu thành công! Mật khẩu mới của bạn đã có hiệu lực.')
            return redirect('accounts:profile')
        else:
            messages.error(
                request,
                'Đổi mật khẩu không thành công. Vui lòng kiểm tra lại thông tin.'
            )
    else:
        form = CustomPasswordChangeForm(user=request.user)

    return render(request, 'accounts/password_change.html', {'form': form})


@login_required
def favorite_list_view(request):
    """
    Hiển thị danh sách tài liệu yêu thích của chính request.user.
    Chỉ hiển thị các tài liệu hiện đang ở trạng thái Public + Approved.
    """
    favorites_qs = (
        Favorite.objects.filter(
            user=request.user,
            document__status=Document.Status.APPROVED,
            document__visibility=Document.Visibility.PUBLIC,
        )
        .select_related('document', 'document__category', 'document__uploader')
        .order_by('-created_at')
    )
    paginator = Paginator(favorites_qs, 12)
    page_obj = paginator.get_page(request.GET.get('page'))

    return render(request, 'accounts/favorite_list.html', {
        'page_obj': page_obj,
        'favorites': page_obj.object_list,
    })


@login_required
def user_report_list_view(request):
    """
    Hiển thị lịch sử báo cáo vi phạm do chính request.user đã gửi.
    Tuyệt đối không hiển thị báo cáo của người dùng khác.
    """
    reports_qs = (
        Report.objects.filter(reporter=request.user)
        .select_related('document', 'comment', 'comment__document', 'reviewed_by')
        .order_by('-created_at')
    )
    paginator = Paginator(reports_qs, 15)
    page_obj = paginator.get_page(request.GET.get('page'))

    return render(request, 'accounts/report_list.html', {
        'page_obj': page_obj,
        'reports': page_obj.object_list,
    })


