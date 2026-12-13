from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management.base import BaseCommand

from categories.models import Category
from documents.models import Document

User = get_user_model()

SYNTHETIC_CATEGORIES = [
    {
        'name': 'Lập trình Python & Django',
        'slug': 'lap-trinh-python-django',
        'description': 'Tài liệu tổng hợp về Python và Django Web Framework.',
        'icon': 'bi-code-square',
    },
    {
        'name': 'Cơ sở dữ liệu MySQL',
        'slug': 'co-so-du-lieu-mysql',
        'description': 'Thiết kế CSDL quan hệ, SQL và tối ưu truy vấn MySQL.',
        'icon': 'bi-database',
    },
    {
        'name': 'Mạng máy tính',
        'slug': 'mang-may-tinh',
        'description': 'Giáo trình, bài tập mô phỏng giao thức mạng và định tuyến.',
        'icon': 'bi-hdd-network',
    },
    {
        'name': 'An toàn thông tin',
        'slug': 'an-toan-thong-tin',
        'description': 'Tài liệu bảo mật ứng dụng web, mật mã học và kiểm thử an toàn.',
        'icon': 'bi-shield-lock',
    },
    {
        'name': 'Công nghệ phần mềm',
        'slug': 'cong-nghe-phan-mem',
        'description': 'Phân tích thiết kế hướng đối tượng, kiểm thử phần mềm và quản lý dự án.',
        'icon': 'bi-diagram-3',
    },
]

SYNTHETIC_PDF_BYTES = (
    b'%PDF-1.4\n'
    b'1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n'
    b'2 0 obj\n<< /Type /Pages /Kids [] /Count 0 >>\nendobj\n'
    b'%%EOF\n'
)


class Command(BaseCommand):
    help = (
        'Khởi tạo dữ liệu danh mục và tài liệu tổng hợp (synthetic) phục vụ trình diễn hệ thống DocShare.\n'
        'Hoạt động idempotent, không ghi đè dữ liệu hiện có và không tạo tài khoản đặc quyền với mật khẩu cố định.'
    )

    def add_arguments(self, parser):
        parser.add_argument(
            '--uploader',
            type=str,
            default='',
            help='Username của người dùng đã tồn tại để gắn làm uploader cho 2 tài liệu mẫu (tùy chọn).',
        )

    def handle(self, *args, **options):
        cat_created_count = 0
        for item in SYNTHETIC_CATEGORIES:
            # Kiểm tra theo cả slug và name (iexact) để không xung đột với dữ liệu sẵn có
            exists = Category.objects.filter(slug=item['slug']).exists() or Category.objects.filter(
                name__iexact=item['name']
            ).exists()
            if not exists:
                Category.objects.create(
                    name=item['name'],
                    slug=item['slug'],
                    description=item['description'],
                    icon=item['icon'],
                    is_active=True,
                )
                cat_created_count += 1

        self.stdout.write(
            self.style.SUCCESS(
                f'Danh mục mẫu: tạo mới {cat_created_count}, tổng danh mục hiện có: {Category.objects.count()}.'
            )
        )

        uploader_username = (options.get('uploader') or '').strip()
        if not uploader_username:
            self.stdout.write(
                self.style.NOTICE(
                    'Bỏ qua tạo tài liệu mẫu (truyền --uploader <username> nếu muốn gắn tài liệu tổng hợp vào user có sẵn).'
                )
            )
            return

        uploader = User.objects.filter(username=uploader_username).first()
        if not uploader:
            self.stdout.write(
                self.style.WARNING(
                    f'Không tìm thấy người dùng "{uploader_username}". Không tự động tạo user mới để đảm bảo an toàn.'
                )
            )
            return

        default_category = Category.objects.filter(slug='lap-trinh-python-django').first() or Category.objects.first()
        sample_docs = [
            {
                'slug': 'demo-tai-lieu-django-co-ban',
                'title': 'Tài liệu mẫu Django Cơ bản (Demo)',
                'description': 'Tài liệu PDF tổng hợp phục vụ trình diễn luồng duyệt và tải tài liệu công khai.',
                'status': Document.Status.APPROVED,
                'visibility': Document.Visibility.PUBLIC,
            },
            {
                'slug': 'demo-tai-lieu-cho-kiem-duyet',
                'title': 'Đề cương mẫu chờ kiểm duyệt (Demo)',
                'description': 'Tài liệu PDF tổng hợp ở trạng thái Chờ duyệt để kiểm thử hàng đợi Moderator.',
                'status': Document.Status.PENDING,
                'visibility': Document.Visibility.PUBLIC,
            },
        ]

        doc_created_count = 0
        for item in sample_docs:
            if not Document.objects.filter(slug=item['slug']).exists():
                Document.objects.create(
                    title=item['title'],
                    slug=item['slug'],
                    description=item['description'],
                    category=default_category,
                    uploader=uploader,
                    file=SimpleUploadedFile(
                        f"{item['slug']}.pdf",
                        SYNTHETIC_PDF_BYTES,
                        content_type='application/pdf',
                    ),
                    original_filename=f"{item['slug']}.pdf",
                    file_size=len(SYNTHETIC_PDF_BYTES),
                    file_extension='.pdf',
                    mime_type='application/pdf',
                    status=item['status'],
                    visibility=item['visibility'],
                )
                doc_created_count += 1

        self.stdout.write(
            self.style.SUCCESS(
                f'Tài liệu mẫu cho "{uploader.username}": tạo mới {doc_created_count} tài liệu.'
            )
        )
