from django import forms
from .models import Category


class CategoryForm(forms.ModelForm):
    """
    Form tạo và chỉnh sửa danh mục tài liệu dành cho Quản trị viên.
    """
    name = forms.CharField(
        label='Tên danh mục',
        max_length=100,
        required=True,
        widget=forms.TextInput(attrs={
            'class': 'form-control',
            'placeholder': 'Ví dụ: Công nghệ Thông tin',
        })
    )
    description = forms.CharField(
        label='Mô tả danh mục',
        required=False,
        widget=forms.Textarea(attrs={
            'class': 'form-control',
            'rows': 3,
            'placeholder': 'Mô tả ngắn gọn về các tài liệu thuộc danh mục này...',
        })
    )
    icon = forms.CharField(
        label='Biểu tượng (Bootstrap Icon)',
        max_length=50,
        required=False,
        initial='bi-folder',
        help_text='Nhập tên lớp Bootstrap Icon, ví dụ: bi-folder, bi-book, bi-laptop, bi-code-square',
        widget=forms.TextInput(attrs={
            'class': 'form-control',
            'placeholder': 'bi-folder',
        })
    )
    is_active = forms.BooleanField(
        label='Kích hoạt hiển thị danh mục',
        required=False,
        initial=True,
        widget=forms.CheckboxInput(attrs={
            'class': 'form-check-input',
        })
    )

    class Meta:
        model = Category
        fields = ('name', 'description', 'icon', 'is_active')

    def clean_icon(self):
        icon = self.cleaned_data.get('icon', '').strip()
        return icon or 'bi-folder'
