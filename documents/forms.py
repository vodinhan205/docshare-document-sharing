from django import forms
from django.core.exceptions import ValidationError
from django.db.models import Q

from categories.models import Category
from .models import Document, Rating, Report


class DocumentUploadForm(forms.ModelForm):
    """
    Form tải lên tài liệu mới dành cho người dùng đã đăng nhập.
    Chỉ cho phép nhập: title, description, category, visibility, file.
    Các trường hệ thống (uploader, status, original_filename, file_size,
    file_extension, mime_type, slug, counters) được gán hoàn toàn phía server.
    """
    title = forms.CharField(
        label='Tiêu đề tài liệu',
        max_length=255,
        required=True,
        widget=forms.TextInput(attrs={
            'class': 'form-control',
            'placeholder': 'Ví dụ: Giáo trình Nhập môn Cơ sở dữ liệu MySQL 8.4',
        })
    )
    description = forms.CharField(
        label='Mô tả / Tóm tắt nội dung',
        required=False,
        widget=forms.Textarea(attrs={
            'class': 'form-control',
            'rows': 4,
            'placeholder': 'Giới thiệu ngắn gọn nội dung chính, đối tượng phù hợp hoặc ghi chú về tài liệu...',
        })
    )
    category = forms.ModelChoiceField(
        label='Danh mục',
        queryset=Category.objects.filter(is_active=True).order_by('name'),
        empty_label='-- Chọn danh mục tài liệu --',
        required=True,
        widget=forms.Select(attrs={
            'class': 'form-select',
        })
    )
    visibility = forms.ChoiceField(
        label='Chế độ hiển thị',
        choices=Document.Visibility.choices,
        initial=Document.Visibility.PUBLIC,
        required=True,
        widget=forms.Select(attrs={
            'class': 'form-select',
        }),
        help_text='Công khai: mọi người có thể xem/tải sau khi duyệt. Riêng tư: chỉ mình bạn và quản trị viên xem được.'
    )
    file = forms.FileField(
        label='Tệp tài liệu',
        required=True,
        widget=forms.ClearableFileInput(attrs={
            'class': 'form-control',
            'accept': '.pdf,.doc,.docx,.xls,.xlsx,.ppt,.pptx,.txt,.zip,.rar',
        }),
        help_text='Hỗ trợ: PDF, DOC, DOCX, XLS, XLSX, PPT, PPTX, TXT, ZIP, RAR. Dung lượng tối đa 25 MB.'
    )

    class Meta:
        model = Document
        fields = ('title', 'description', 'category', 'visibility', 'file')

    def clean_title(self):
        title = ' '.join(self.cleaned_data.get('title', '').split())
        if not title:
            raise ValidationError('Tiêu đề tài liệu không được để trống.')
        return title


class DocumentRejectForm(forms.Form):
    """
    Form nhập lý do từ chối tài liệu khi kiểm duyệt.
    Bắt buộc nhập lý do rõ ràng (từ 5 đến 1000 ký tự).
    """
    rejection_reason = forms.CharField(
        label='Lý do từ chối tài liệu',
        min_length=5,
        max_length=1000,
        required=True,
        widget=forms.Textarea(attrs={
            'class': 'form-control',
            'rows': 4,
            'placeholder': 'Nhập lý do từ chối cụ thể để người tải lên biết và chỉnh sửa (tối thiểu 5 ký tự)...',
        }),
        error_messages={
            'required': 'Vui lòng nhập lý do từ chối tài liệu.',
            'min_length': 'Lý do từ chối phải có ít nhất 5 ký tự.',
            'max_length': 'Lý do từ chối không được vượt quá 1000 ký tự.',
        }
    )

    def clean_rejection_reason(self):
        reason = ' '.join(self.cleaned_data.get('rejection_reason', '').split())
        if len(reason) < 5:
            raise ValidationError('Lý do từ chối phải có ít nhất 5 ký tự có nghĩa.')
        return reason


class RatingForm(forms.Form):
    """
    Form gửi hoặc cập nhật điểm đánh giá tài liệu (thang điểm 1 đến 5).
    """
    score = forms.IntegerField(
        label='Điểm đánh giá (1-5 sao)',
        min_value=1,
        max_value=5,
        required=True,
        error_messages={
            'required': 'Vui lòng chọn điểm đánh giá từ 1 đến 5 sao.',
            'invalid': 'Điểm đánh giá phải là một số nguyên từ 1 đến 5.',
            'min_value': 'Điểm đánh giá tối thiểu là 1 sao.',
            'max_value': 'Điểm đánh giá tối đa là 5 sao.',
        }
    )


class ReportForm(forms.ModelForm):
    """
    Form gửi báo cáo vi phạm cho Tài liệu hoặc Bình luận.
    Chỉ nhận `reason` và `description`; mọi trường kiểm soát (reporter, status, reviewed_by, ...)
    được gán phía server.
    """
    reason = forms.ChoiceField(
        label='Lý do báo cáo',
        choices=Report.Reason.choices,
        required=True,
        widget=forms.Select(attrs={'class': 'form-select'})
    )
    description = forms.CharField(
        label='Mô tả chi tiết (Tùy chọn)',
        max_length=1000,
        required=False,
        widget=forms.Textarea(attrs={
            'class': 'form-control',
            'rows': 4,
            'maxlength': '1000',
            'placeholder': 'Cung cấp thêm thông tin cụ thể về vi phạm để đội ngũ kiểm duyệt dễ dàng xem xét...',
        })
    )

    class Meta:
        model = Report
        fields = ('reason', 'description')

    def clean_description(self):
        return self.cleaned_data.get('description', '').strip()


class ReportModerationForm(forms.ModelForm):
    """
    Form xử lý báo cáo vi phạm dành cho Moderator / Administrator có quyền can_manage_report.
    Chỉ cho phép các chuyển đổi trạng thái hợp lệ và bắt buộc ghi chú khi đóng báo cáo (Resolved/Dismissed).
    """
    status = forms.ChoiceField(
        label='Trạng thái xử lý',
        choices=Report.Status.choices,
        required=True,
        widget=forms.Select(attrs={'class': 'form-select'})
    )
    resolution_note = forms.CharField(
        label='Ghi chú xử lý',
        max_length=1000,
        required=False,
        widget=forms.Textarea(attrs={
            'class': 'form-control',
            'rows': 3,
            'maxlength': '1000',
            'placeholder': 'Nhập kết quả xem xét (bắt buộc tối thiểu 5 ký tự khi đánh dấu Đã xử lý hoặc Bỏ qua)...',
        })
    )

    class Meta:
        model = Report
        fields = ('status', 'resolution_note')

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance and self.instance.pk:
            allowed = Report.ALLOWED_STATUS_TRANSITIONS.get(self.instance.status, frozenset())
            self.fields['status'].choices = [
                (val, label) for val, label in Report.Status.choices if val in allowed
            ]

    def clean_resolution_note(self):
        return self.cleaned_data.get('resolution_note', '').strip()

    def clean(self):
        cleaned_data = super().clean()
        new_status = cleaned_data.get('status')
        note = cleaned_data.get('resolution_note', '')

        if self.instance and self.instance.pk and new_status:
            if not self.instance.can_transition_to(new_status):
                self.add_error('status', 'Chuyển đổi trạng thái báo cáo không hợp lệ.')

        if new_status in (Report.Status.RESOLVED, Report.Status.DISMISSED) and len(note) < 5:
            self.add_error(
                'resolution_note',
                'Vui lòng nhập ghi chú xử lý tối thiểu 5 ký tự khi hoàn tất hoặc bỏ qua báo cáo.'
            )
        return cleaned_data




class DocumentEditForm(forms.ModelForm):
    """
    Form chỉnh sửa tài liệu của chính người tải lên.
    Tệp đính kèm là tùy chọn; nếu tải tệp mới thay thế, trạng thái sẽ tự động chuyển về 'pending'.
    """
    title = forms.CharField(
        label='Tiêu đề tài liệu',
        max_length=255,
        required=True,
        widget=forms.TextInput(attrs={
            'class': 'form-control',
        })
    )
    description = forms.CharField(
        label='Mô tả / Tóm tắt nội dung',
        required=False,
        widget=forms.Textarea(attrs={
            'class': 'form-control',
            'rows': 4,
        })
    )
    category = forms.ModelChoiceField(
        label='Danh mục',
        queryset=Category.objects.filter(is_active=True).order_by('name'),
        empty_label='-- Chọn danh mục tài liệu --',
        required=True,
        widget=forms.Select(attrs={
            'class': 'form-select',
        })
    )
    visibility = forms.ChoiceField(
        label='Chế độ hiển thị',
        choices=Document.Visibility.choices,
        required=True,
        widget=forms.Select(attrs={
            'class': 'form-select',
        })
    )
    file = forms.FileField(
        label='Thay thế tệp tài liệu (Tùy chọn)',
        required=False,
        widget=forms.FileInput(attrs={
            'class': 'form-control',
            'accept': '.pdf,.doc,.docx,.xls,.xlsx,.ppt,.pptx,.txt,.zip,.rar',
        }),
        help_text='Chỉ chọn tệp mới nếu bạn muốn thay thế tệp hiện tại. Khi thay thế tệp, tài liệu sẽ chuyển về trạng thái Chờ duyệt.'
    )

    class Meta:
        model = Document
        fields = ('title', 'description', 'category', 'visibility', 'file')

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Giữ lại danh mục hiện tại của tài liệu nếu danh mục đó bị vô hiệu hóa sau khi đăng,
        # nhưng không cho phép chọn các danh mục inactive khác.
        if self.instance and self.instance.pk and self.instance.category_id:
            self.fields['category'].queryset = Category.objects.filter(
                Q(is_active=True) | Q(pk=self.instance.category_id)
            ).order_by('name')

    def clean_title(self):
        title = ' '.join(self.cleaned_data.get('title', '').split())
        if not title:
            raise ValidationError('Tiêu đề tài liệu không được để trống.')
        return title


class DocumentRejectForm(forms.Form):
    """
    Form nhập lý do từ chối tài liệu khi kiểm duyệt.
    Bắt buộc nhập lý do rõ ràng (từ 5 đến 1000 ký tự).
    """
    rejection_reason = forms.CharField(
        label='Lý do từ chối tài liệu',
        min_length=5,
        max_length=1000,
        required=True,
        widget=forms.Textarea(attrs={
            'class': 'form-control',
            'rows': 4,
            'placeholder': 'Nhập lý do từ chối cụ thể để người tải lên biết và chỉnh sửa (tối thiểu 5 ký tự)...',
        }),
        error_messages={
            'required': 'Vui lòng nhập lý do từ chối tài liệu.',
            'min_length': 'Lý do từ chối phải có ít nhất 5 ký tự.',
            'max_length': 'Lý do từ chối không được vượt quá 1000 ký tự.',
        }
    )

    def clean_rejection_reason(self):
        reason = ' '.join(self.cleaned_data.get('rejection_reason', '').split())
        if len(reason) < 5:
            raise ValidationError('Lý do từ chối phải có ít nhất 5 ký tự có nghĩa.')
        return reason


class RatingForm(forms.Form):
    """
    Form gửi hoặc cập nhật điểm đánh giá tài liệu (thang điểm 1 đến 5).
    """
    score = forms.IntegerField(
        label='Điểm đánh giá (1-5 sao)',
        min_value=1,
        max_value=5,
        required=True,
        error_messages={
            'required': 'Vui lòng chọn điểm đánh giá từ 1 đến 5 sao.',
            'invalid': 'Điểm đánh giá phải là một số nguyên từ 1 đến 5.',
            'min_value': 'Điểm đánh giá tối thiểu là 1 sao.',
            'max_value': 'Điểm đánh giá tối đa là 5 sao.',
        }
    )


class ReportForm(forms.ModelForm):
    """
    Form gửi báo cáo vi phạm cho Tài liệu hoặc Bình luận.
    Chỉ nhận `reason` và `description`; mọi trường kiểm soát (reporter, status, reviewed_by, ...)
    được gán phía server.
    """
    reason = forms.ChoiceField(
        label='Lý do báo cáo',
        choices=Report.Reason.choices,
        required=True,
        widget=forms.Select(attrs={'class': 'form-select'})
    )
    description = forms.CharField(
        label='Mô tả chi tiết (Tùy chọn)',
        max_length=1000,
        required=False,
        widget=forms.Textarea(attrs={
            'class': 'form-control',
            'rows': 4,
            'maxlength': '1000',
            'placeholder': 'Cung cấp thêm thông tin cụ thể về vi phạm để đội ngũ kiểm duyệt dễ dàng xem xét...',
        })
    )

    class Meta:
        model = Report
        fields = ('reason', 'description')

    def clean_description(self):
        return self.cleaned_data.get('description', '').strip()


class ReportModerationForm(forms.ModelForm):
    """
    Form xử lý báo cáo vi phạm dành cho Moderator / Administrator có quyền can_manage_report.
    Chỉ cho phép các chuyển đổi trạng thái hợp lệ và bắt buộc ghi chú khi đóng báo cáo (Resolved/Dismissed).
    """
    status = forms.ChoiceField(
        label='Trạng thái xử lý',
        choices=Report.Status.choices,
        required=True,
        widget=forms.Select(attrs={'class': 'form-select'})
    )
    resolution_note = forms.CharField(
        label='Ghi chú xử lý',
        max_length=1000,
        required=False,
        widget=forms.Textarea(attrs={
            'class': 'form-control',
            'rows': 3,
            'maxlength': '1000',
            'placeholder': 'Nhập kết quả xem xét (bắt buộc tối thiểu 5 ký tự khi đánh dấu Đã xử lý hoặc Bỏ qua)...',
        })
    )

    class Meta:
        model = Report
        fields = ('status', 'resolution_note')

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance and self.instance.pk:
            allowed = Report.ALLOWED_STATUS_TRANSITIONS.get(self.instance.status, frozenset())
            self.fields['status'].choices = [
                (val, label) for val, label in Report.Status.choices if val in allowed
            ]

    def clean_resolution_note(self):
        return self.cleaned_data.get('resolution_note', '').strip()

    def clean(self):
        cleaned_data = super().clean()
        new_status = cleaned_data.get('status')
        note = cleaned_data.get('resolution_note', '')

        if self.instance and self.instance.pk and new_status:
            if not self.instance.can_transition_to(new_status):
                self.add_error('status', 'Chuyển đổi trạng thái báo cáo không hợp lệ.')

        if new_status in (Report.Status.RESOLVED, Report.Status.DISMISSED) and len(note) < 5:
            self.add_error(
                'resolution_note',
                'Vui lòng nhập ghi chú xử lý tối thiểu 5 ký tự khi hoàn tất hoặc bỏ qua báo cáo.'
            )
        return cleaned_data


