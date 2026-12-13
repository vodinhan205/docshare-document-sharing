from django import forms
from django.core.exceptions import ValidationError

from .models import Comment


class CommentForm(forms.ModelForm):
    """
    Form tạo và chỉnh sửa bình luận văn bản thuần túy (plain text).
    Chỉ cho phép nhập `content`; mọi trường hệ thống (user, document, is_visible)
    đều được gán và kiểm soát phía server.
    """
    content = forms.CharField(
        label='Nội dung bình luận',
        max_length=2000,
        required=True,
        widget=forms.Textarea(attrs={
            'class': 'form-control',
            'rows': 3,
            'placeholder': 'Chia sẻ nhận xét hoặc đặt câu hỏi về tài liệu này (tối đa 2.000 ký tự)...',
            'maxlength': '2000',
        }),
        error_messages={
            'required': 'Vui lòng nhập nội dung bình luận.',
            'max_length': 'Nội dung bình luận không được vượt quá 2.000 ký tự.',
        }
    )

    class Meta:
        model = Comment
        fields = ('content',)

    def clean_content(self):
        content = self.cleaned_data.get('content', '').strip()
        if not content:
            raise ValidationError('Nội dung bình luận không được để trống hoặc chỉ chứa khoảng trắng.')
        if len(content) > 2000:
            raise ValidationError('Nội dung bình luận không được vượt quá 2.000 ký tự.')
        return content
