from datetime import timedelta
import io
import os
import re
import shutil
import tempfile
import zipfile
from unittest.mock import patch

from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group, Permission
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.db import IntegrityError, transaction
from django.db.models import ProtectedError
from django.http import FileResponse
from django.test import Client, TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from categories.models import Category
from comments.models import Comment
from documents.models import Document, Download, Favorite, Rating, Report
from documents.storage import PrivateDocumentStorage
from documents.utils import document_file_path, sanitize_original_filename
from documents.validators import MAX_DOCUMENT_SIZE, validate_document_file

User = get_user_model()

TEST_PRIVATE_MEDIA = tempfile.mkdtemp()
TEST_PUBLIC_MEDIA = tempfile.mkdtemp()


def make_ooxml_bytes(member_path: str) -> bytes:
    """Tạo tệp OOXML (DOCX/XLSX/PPTX) hợp lệ trong bộ nhớ."""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, 'w', zipfile.ZIP_DEFLATED) as zf:
        zf.writestr('[Content_Types].xml', '<?xml version="1.0" encoding="UTF-8"?><Types></Types>')
        zf.writestr(member_path, '<root>valid content</root>')
    return buf.getvalue()


def make_zip_bytes() -> bytes:
    """Tạo tệp ZIP thông thường hợp lệ trong bộ nhớ."""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, 'w', zipfile.ZIP_DEFLATED) as zf:
        zf.writestr('readme.txt', 'hello docshare')
    return buf.getvalue()


@override_settings(PRIVATE_MEDIA_ROOT=TEST_PRIVATE_MEDIA, MEDIA_ROOT=TEST_PUBLIC_MEDIA)
class DocumentModelAndStorageTest(TestCase):
    """Kiểm thử Document Model, quan hệ, ràng buộc và PrivateDocumentStorage."""

    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(TEST_PRIVATE_MEDIA, ignore_errors=True)
        shutil.rmtree(TEST_PUBLIC_MEDIA, ignore_errors=True)

    def setUp(self):
        self.category = Category.objects.create(name='Kỹ thuật Phần mềm')
        self.uploader = User.objects.create_user(
            username='sinhvien_doc',
            email='sinhvien_doc@example.com',
            password='StrongPassword2026@!',
            full_name='Nguyễn Văn Tài Liệu'
        )
        self.storage = PrivateDocumentStorage(location=TEST_PRIVATE_MEDIA)

    def _create_sample_pdf(self, name='sample.pdf'):
        return SimpleUploadedFile(name, b'%PDF-1.4\n1 0 obj\n<<>>\nendobj\n', content_type='application/pdf')

    def test_create_document_defaults_and_relationships(self):
        """Tài liệu mới tạo phải có status='pending', uploader là CustomUser và gắn đúng Category."""
        pdf = self._create_sample_pdf('bai_giang_django.pdf')
        doc = Document(
            title='Bài giảng Django 5.2 LTS',
            description='Tài liệu hướng dẫn Django',
            category=self.category,
            uploader=self.uploader,
            original_filename='bai_giang_django.pdf',
            file_size=pdf.size,
            file_extension='.pdf',
            mime_type='application/pdf',
        )
        # Lưu bằng storage trỏ tới TEST_PRIVATE_MEDIA
        doc.file.storage = self.storage
        doc.file.save('bai_giang_django.pdf', pdf, save=False)
        doc.save()

        self.assertEqual(doc.status, Document.Status.PENDING)
        self.assertNotEqual(doc.status, Document.Status.APPROVED)
        self.assertEqual(doc.visibility, Document.Visibility.PUBLIC)
        self.assertEqual(doc.uploader, self.uploader)
        self.assertEqual(doc.category, self.category)
        self.assertEqual(str(doc), 'Bài giảng Django 5.2 LTS')
        self.assertEqual(doc.slug, 'bai-giang-django-52-lts')

    def test_visibility_choices_and_validation(self):
        """Kiểm tra lựa chọn visibility (public/private) và validate choices trong clean()."""
        pdf = self._create_sample_pdf()
        doc = Document(
            title='Tài liệu nội bộ',
            category=self.category,
            uploader=self.uploader,
            file=pdf,
            original_filename='sample.pdf',
            file_size=pdf.size,
            file_extension='.pdf',
            mime_type='application/pdf',
            visibility=Document.Visibility.PRIVATE,
            status='invalid_status',
        )
        with self.assertRaises(ValidationError) as ctx:
            doc.clean()
        self.assertIn('status', ctx.exception.message_dict)

        doc.status = Document.Status.PENDING
        doc.visibility = 'unlisted'
        with self.assertRaises(ValidationError) as ctx2:
            doc.clean()
        self.assertIn('visibility', ctx2.exception.message_dict)

    def test_unique_slug_enforcement(self):
        """Không cho phép trùng slug tài liệu ở mức cơ sở dữ liệu."""
        pdf1 = self._create_sample_pdf('doc1.pdf')
        pdf2 = self._create_sample_pdf('doc2.pdf')
        doc1 = Document(
            title='Tài liệu A',
            slug='tai-lieu-chung',
            category=self.category,
            uploader=self.uploader,
            original_filename='doc1.pdf',
            file_size=pdf1.size,
            file_extension='.pdf',
            mime_type='application/pdf',
        )
        doc1.file.storage = self.storage
        doc1.file.save('doc1.pdf', pdf1, save=False)
        doc1.save()

        doc2 = Document(
            title='Tài liệu B',
            slug='tai-lieu-chung',
            category=self.category,
            uploader=self.uploader,
            original_filename='doc2.pdf',
            file_size=pdf2.size,
            file_extension='.pdf',
            mime_type='application/pdf',
        )
        doc2.file.storage = self.storage
        doc2.file.save('doc2.pdf', pdf2, save=False)
        with self.assertRaises(IntegrityError):
            doc2.save()

    def test_deactivated_uploader_preserves_documents_and_delete_protected(self):
        """Vô hiệu hóa uploader (is_active=False) vẫn giữ nguyên tài liệu; xóa uploader bị chặn (PROTECT)."""
        pdf = self._create_sample_pdf()
        doc = Document(
            title='Tài liệu bền vững',
            category=self.category,
            uploader=self.uploader,
            original_filename='sample.pdf',
            file_size=pdf.size,
            file_extension='.pdf',
            mime_type='application/pdf',
        )
        doc.file.storage = self.storage
        doc.file.save('sample.pdf', pdf, save=False)
        doc.save()

        self.uploader.is_active = False
        self.uploader.save()

        refreshed = Document.objects.get(pk=doc.pk)
        self.assertEqual(refreshed.uploader_id, self.uploader.pk)
        self.assertFalse(refreshed.uploader.is_active)

        with self.assertRaises(ProtectedError):
            self.uploader.delete()

    def test_indexes_and_constraints_configured(self):
        """Kiểm tra các index và UniqueConstraint đã được khai báo trên Document._meta."""
        index_names = {idx.name for idx in Document._meta.indexes}
        self.assertIn('doc_status_vis_created_idx', index_names)
        self.assertIn('doc_cat_status_vis_idx', index_names)
        self.assertIn('doc_uploader_created_idx', index_names)
        self.assertIn('doc_created_at_idx', index_names)

        constraint_names = {c.name for c in Document._meta.constraints}
        self.assertIn('unique_document_slug', constraint_names)

    def test_private_storage_location_uuid_and_no_public_url(self):
        """
        Tệp phải được ghi trong PRIVATE_MEDIA_ROOT với tên UUID4 32 ký tự hex,
        không nằm trong MEDIA_ROOT, và việc truy cập .url phải báo lỗi ValueError.
        """
        pdf = self._create_sample_pdf('../../../../secret_report.pdf')
        doc = Document(
            title='Báo cáo mật',
            category=self.category,
            uploader=self.uploader,
            original_filename='../../../../secret_report.pdf',
            file_size=pdf.size,
            file_extension='.pdf',
            mime_type='application/pdf',
        )
        doc.file.storage = self.storage
        doc.file.save('../../../../secret_report.pdf', pdf, save=False)
        doc.save()

        # Tên tệp vật lý phải khớp pattern documents/YYYY/MM/<32 hex>.pdf
        self.assertRegex(
            doc.file.name,
            r'^documents/\d{4}/\d{2}/[0-9a-f]{32}\.pdf$'
        )
        self.assertNotIn('secret_report', doc.file.name)
        self.assertEqual(doc.original_filename, 'secret_report.pdf')

        # Tệp tồn tại trong TEST_PRIVATE_MEDIA, không tồn tại trong TEST_PUBLIC_MEDIA
        expected_private_path = os.path.join(TEST_PRIVATE_MEDIA, *doc.file.name.split('/'))
        unexpected_public_path = os.path.join(TEST_PUBLIC_MEDIA, *doc.file.name.split('/'))
        self.assertTrue(os.path.exists(expected_private_path))
        self.assertFalse(os.path.exists(unexpected_public_path))

        # Gọi doc.file.url hoặc storage.url() phải thất bại an toàn bằng ValueError
        with self.assertRaises(ValueError):
            _ = doc.file.url
        with self.assertRaises(ValueError):
            self.storage.url(doc.file.name)

        # Truy cập qua MEDIA_URL không thể tìm thấy tài liệu riêng tư
        client = Client()
        response = client.get(f'{settings.MEDIA_URL}{doc.file.name}')
        self.assertEqual(response.status_code, 404)


class DocumentValidatorsAndSanitizationTest(TestCase):
    """Kiểm thử chi tiết bộ validator định dạng, magic bytes và làm sạch tên tệp."""

    def test_valid_pdf_accepted_even_with_untrusted_content_type(self):
        """PDF hợp lệ được chấp nhận ngay cả khi trình duyệt gửi Content-Type sai."""
        f = SimpleUploadedFile('lecture.PDF', b'%PDF-1.7\n1 0 obj\n', content_type='application/octet-stream')
        validate_document_file(f)  # Không ném ValidationError

    def test_invalid_pdf_signature_rejected(self):
        """Tệp .pdf nhưng nội dung không có chữ ký %PDF- phải bị từ chối."""
        f = SimpleUploadedFile('fake.pdf', b'<html><body>Not a PDF</body></html>', content_type='application/pdf')
        with self.assertRaises(ValidationError):
            validate_document_file(f)

    def test_valid_legacy_office_ole2_accepted(self):
        """Các tệp .doc, .xls, .ppt với chữ ký OLE2 hợp lệ được chấp nhận."""
        ole_header = b'\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1' + b'\x00' * 64
        for ext in ('.doc', '.xls', '.ppt'):
            f = SimpleUploadedFile(f'file{ext}', ole_header, content_type='application/octet-stream')
            validate_document_file(f)

    def test_valid_ooxml_structures_accepted(self):
        """DOCX, XLSX, PPTX có cấu trúc ZIP + thành viên nội bộ hợp lệ được chấp nhận."""
        cases = [
            ('doc.docx', 'word/document.xml'),
            ('sheet.xlsx', 'xl/workbook.xml'),
            ('slides.pptx', 'ppt/presentation.xml'),
        ]
        for filename, member in cases:
            f = SimpleUploadedFile(filename, make_ooxml_bytes(member), content_type='application/octet-stream')
            validate_document_file(f)

    def test_zip_renamed_to_docx_rejected(self):
        """Tệp ZIP thông thường đổi đuôi thành .docx phải bị từ chối vì thiếu word/document.xml."""
        f = SimpleUploadedFile('fake.docx', make_zip_bytes(), content_type='application/vnd.openxmlformats-officedocument.wordprocessingml.document')
        with self.assertRaises(ValidationError):
            validate_document_file(f)

    def test_renamed_executable_rejected(self):
        """Tệp thực thi (MZ/PE, ELF) đổi đuôi thành .pdf/.docx/.txt phải bị từ chối."""
        pe_bytes = b'MZ\x90\x00\x03\x00\x00\x00' + b'\x00' * 50
        elf_bytes = b'\x7fELF\x02\x01\x01\x00' + b'\x00' * 50

        for name in ('malware.pdf', 'malware.docx', 'malware.txt', 'malware.zip'):
            with self.assertRaises(ValidationError):
                validate_document_file(SimpleUploadedFile(name, pe_bytes, content_type='application/pdf'))
            with self.assertRaises(ValidationError):
                validate_document_file(SimpleUploadedFile(name, elf_bytes, content_type='application/pdf'))

    def test_executable_extension_rejected(self):
        """Các phần mở rộng thực thi hoặc script (.exe, .php, .bat, .py, .js) bị từ chối."""
        for ext in ('.exe', '.php', '.bat', '.sh', '.py', '.js'):
            f = SimpleUploadedFile(f'script{ext}', b'echo hello', content_type='text/plain')
            with self.assertRaises(ValidationError):
                validate_document_file(f)

    def test_valid_zip_and_rar_accepted(self):
        """ZIP hợp lệ và RAR4/RAR5 hợp lệ được chấp nhận."""
        zip_file = SimpleUploadedFile('archive.zip', make_zip_bytes(), content_type='application/zip')
        validate_document_file(zip_file)

        rar4 = SimpleUploadedFile('archive4.rar', b'Rar!\x1a\x07\x00' + b'\x00' * 32, content_type='application/x-rar-compressed')
        validate_document_file(rar4)

        rar5 = SimpleUploadedFile('archive5.rar', b'Rar!\x1a\x07\x01\x00' + b'\x00' * 32, content_type='application/x-rar-compressed')
        validate_document_file(rar5)

    def test_unsupported_extension_rejected(self):
        """Phần mở rộng không thuộc whitelist (.html, .svg, .mp4) bị từ chối."""
        for name in ('page.html', 'image.svg', 'video.mp4'):
            f = SimpleUploadedFile(name, b'<svg></svg>', content_type='image/svg+xml')
            with self.assertRaises(ValidationError):
                validate_document_file(f)

    def test_file_exceeding_25mb_rejected(self):
        """Tệp vượt quá giới hạn 25 MB phải bị từ chối trước khi đọc toàn bộ vào RAM."""
        class OversizedMockFile(io.BytesIO):
            name = 'huge.pdf'
            size = MAX_DOCUMENT_SIZE + 1

        oversized = OversizedMockFile(b'%PDF-1.4\n')
        with self.assertRaises(ValidationError) as ctx:
            validate_document_file(oversized)
        self.assertIn('25 MB', str(ctx.exception))

    def test_valid_txt_and_invalid_binary_txt(self):
        """TXT UTF-8 hợp lệ được chấp nhận; TXT chứa null byte hoặc dữ liệu nhị phân bị từ chối."""
        valid_txt = SimpleUploadedFile(
            'notes.txt',
            'Tài liệu ôn tập Python & Django 5.2\nDòng 2\tTab'.encode('utf-8'),
            content_type='text/plain'
        )
        validate_document_file(valid_txt)

        binary_txt = SimpleUploadedFile('binary.txt', b'hello\x00world\x01\x02', content_type='text/plain')
        with self.assertRaises(ValidationError):
            validate_document_file(binary_txt)

        invalid_utf8_txt = SimpleUploadedFile('bad_encoding.txt', b'\xff\xfe\xfd\x80', content_type='text/plain')
        with self.assertRaises(ValidationError):
            validate_document_file(invalid_utf8_txt)

    def test_path_traversal_and_header_injection_sanitization(self):
        """Làm sạch đường dẫn traversal, dấu phân cách Windows/Unix và ký tự điều khiển CR/LF."""
        dirty = '../../etc/passwd\r\nSet-Cookie: admin=1.pdf'
        clean = sanitize_original_filename(dirty)
        self.assertNotIn('..', clean)
        self.assertNotIn('/', clean)
        self.assertNotIn('\\', clean)
        self.assertNotIn('\r', clean)
        self.assertNotIn('\n', clean)
        self.assertTrue(clean.endswith('.pdf'))

        win_dirty = 'C:\\Users\\Hacker\\..\\..\\secret\\bai_tap.docx'
        win_clean = sanitize_original_filename(win_dirty)
        self.assertEqual(win_clean, 'bai_tap.docx')

        generated_path = document_file_path(None, win_dirty)
        self.assertRegex(generated_path, r'^documents/\d{4}/\d{2}/[0-9a-f]{32}\.docx$')

    def test_utf8_multibyte_character_across_chunk_boundary(self):
        """Ký tự Unicode nhiều byte nằm vắt qua ranh giới chunk 64KB vẫn phải hợp lệ."""
        # 65535 byte ASCII + 3 byte UTF-8 ('ệ' = \xe1\xbb\x87) => cắt ngang ranh giới 65536
        content = b'a' * 65535 + 'ệ'.encode('utf-8') + b' end'
        txt_file = SimpleUploadedFile('unicode_boundary.txt', content, content_type='text/plain')
        validate_document_file(txt_file)


@override_settings(PRIVATE_MEDIA_ROOT=TEST_PRIVATE_MEDIA, MEDIA_ROOT=TEST_PUBLIC_MEDIA)
class DocumentUploadAndManagementTest(TestCase):
    """Kiểm thử Upload, Chỉnh sửa, Thay thế tệp, Xóa, Chi tiết và Bảo mật quyền sở hữu (Phase 4B)."""

    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(TEST_PRIVATE_MEDIA, ignore_errors=True)
        shutil.rmtree(TEST_PUBLIC_MEDIA, ignore_errors=True)

    def setUp(self):
        self.client = Client()
        self.owner = User.objects.create_user(
            username='owner_user',
            email='owner@example.com',
            password='Password123!',
            full_name='Chủ Sở Hữu'
        )
        self.other_user = User.objects.create_user(
            username='other_user',
            email='other@example.com',
            password='Password123!',
            full_name='Người Dùng Khác'
        )
        self.active_cat = Category.objects.create(name='Toán Tin học', is_active=True)
        self.inactive_cat = Category.objects.create(name='Danh mục khóa', is_active=False)

    def _pdf(self, name='tailieu.pdf', content=b'%PDF-1.4\n1 0 obj\n<<>>\nendobj\n'):
        return SimpleUploadedFile(name, content, content_type='application/pdf')

    def test_upload_requires_login(self):
        """Người dùng chưa đăng nhập bị chuyển hướng đến trang đăng nhập."""
        url = reverse('documents:upload')
        res = self.client.get(url)
        self.assertRedirects(res, f"{reverse('accounts:login')}?next={url}")

    def test_valid_upload_creates_pending_document_in_private_storage(self):
        """Upload hợp lệ tạo Document trạng thái Pending, lưu tại PRIVATE_MEDIA_ROOT, không lộ public URL."""
        self.client.force_login(self.owner)
        pdf = self._pdf('../../evil_path/de_thi_cuoi_ky.pdf')
        res = self.client.post(reverse('documents:upload'), data={
            'title': 'Đề thi cuối kỳ Cơ sở dữ liệu',
            'description': 'Tài liệu ôn tập học kỳ 2',
            'category': self.active_cat.pk,
            'visibility': Document.Visibility.PUBLIC,
            'file': pdf,
            # Giả mạo các trường server-only
            'status': Document.Status.APPROVED,
            'uploader': self.other_user.pk,
            'file_size': 9999999,
            'mime_type': 'text/plain',
        })
        self.assertRedirects(res, reverse('documents:my_list'))

        doc = Document.objects.get(title='Đề thi cuối kỳ Cơ sở dữ liệu')
        self.assertEqual(doc.status, Document.Status.PENDING)
        self.assertEqual(doc.uploader, self.owner)
        self.assertEqual(doc.original_filename, 'de_thi_cuoi_ky.pdf')
        self.assertEqual(doc.file_size, pdf.size)
        self.assertEqual(doc.file_extension, '.pdf')
        self.assertEqual(doc.mime_type, 'application/pdf')

        # Kiểm tra tệp lưu ở TEST_PRIVATE_MEDIA với UUID4 hex, KHÔNG lưu ở TEST_PUBLIC_MEDIA
        self.assertRegex(doc.file.name, r'^documents/\d{4}/\d{2}/[0-9a-f]{32}\.pdf$')
        self.assertTrue(os.path.exists(os.path.join(TEST_PRIVATE_MEDIA, *doc.file.name.split('/'))))
        self.assertFalse(os.path.exists(os.path.join(TEST_PUBLIC_MEDIA, *doc.file.name.split('/'))))

        with self.assertRaises(ValueError):
            _ = doc.file.url

        # Thống kê trên hồ sơ người dùng phản ánh số lượng thực tế
        profile_res = self.client.get(reverse('accounts:profile'))
        self.assertEqual(profile_res.context['stats']['uploaded_documents'], 1)

    def test_upload_rejects_inactive_category_and_invalid_files(self):
        """Không cho phép chọn danh mục inactive hoặc tải lên tệp giả mạo/ngoài whitelist."""
        self.client.force_login(self.owner)

        # Danh mục inactive bị từ chối
        res_cat = self.client.post(reverse('documents:upload'), data={
            'title': 'Tài liệu chọn danh mục ẩn',
            'category': self.inactive_cat.pk,
            'visibility': Document.Visibility.PUBLIC,
            'file': self._pdf(),
        })
        self.assertEqual(res_cat.status_code, 200)
        self.assertTrue(res_cat.context['form'].has_error('category'))

        # Tệp thực thi đổi đuôi bị từ chối
        fake_exe = SimpleUploadedFile('virus.pdf', b'MZ\x90\x00\x03\x00', content_type='application/pdf')
        res_exe = self.client.post(reverse('documents:upload'), data={
            'title': 'Tệp độc hại',
            'category': self.active_cat.pk,
            'visibility': Document.Visibility.PUBLIC,
            'file': fake_exe,
        })
        self.assertEqual(res_exe.status_code, 200)
        self.assertTrue(res_exe.context['form'].has_error('file'))
        self.assertEqual(Document.objects.count(), 0)

    def test_detail_authorization_and_no_path_leakage(self):
        """Kiểm tra phân quyền xem chi tiết và bảo đảm không lộ đường dẫn vật lý trên HTML."""
        pdf = self._pdf()
        doc = Document.objects.create(
            title='Tài liệu riêng tư của Owner',
            category=self.active_cat,
            uploader=self.owner,
            file=pdf,
            original_filename='secret.pdf',
            file_size=pdf.size,
            file_extension='.pdf',
            mime_type='application/pdf',
            status=Document.Status.PENDING,
            visibility=Document.Visibility.PRIVATE,
        )
        detail_url = reverse('documents:detail', args=[doc.slug])

        # Guest và user khác bị 403
        self.assertEqual(self.client.get(detail_url).status_code, 403)
        self.client.force_login(self.other_user)
        self.assertEqual(self.client.get(detail_url).status_code, 403)

        # Owner xem được và không lộ đường dẫn vật lý hay TEST_PRIVATE_MEDIA
        self.client.force_login(self.owner)
        owner_res = self.client.get(detail_url)
        self.assertEqual(owner_res.status_code, 200)
        self.assertNotContains(owner_res, TEST_PRIVATE_MEDIA)
        self.assertNotContains(owner_res, doc.file.name)

        # Khi chuyển sang Public + Approved, Guest xem được metadata
        doc.status = Document.Status.APPROVED
        doc.visibility = Document.Visibility.PUBLIC
        doc.save()
        self.client.logout()
        self.assertEqual(self.client.get(detail_url).status_code, 200)

    def test_ownership_blocks_other_user_edit_and_delete(self):
        """Người dùng khác không được phép chỉnh sửa hoặc xóa tài liệu của Owner."""
        pdf = self._pdf()
        doc = Document.objects.create(
            title='Tài liệu của Owner',
            category=self.active_cat,
            uploader=self.owner,
            file=pdf,
            original_filename='owner.pdf',
            file_size=pdf.size,
            file_extension='.pdf',
            mime_type='application/pdf',
        )
        self.client.force_login(self.other_user)
        self.assertEqual(self.client.get(reverse('documents:edit', args=[doc.slug])).status_code, 403)
        self.assertEqual(self.client.post(reverse('documents:edit', args=[doc.slug]), data={'title': 'Hack'}).status_code, 403)
        self.assertEqual(self.client.get(reverse('documents:delete', args=[doc.slug])).status_code, 403)
        self.assertEqual(self.client.post(reverse('documents:delete', args=[doc.slug])).status_code, 403)
        self.assertTrue(Document.objects.filter(pk=doc.pk).exists())

    def test_file_replacement_resets_status_and_cleans_old_file_on_commit(self):
        """Thay thế tệp mới chuyển status về Pending, cập nhật metadata và xóa tệp cũ sau commit."""
        pdf_old = self._pdf('old_doc.pdf', b'%PDF-1.4\nold content\n')
        doc = Document.objects.create(
            title='Tài liệu đã duyệt',
            category=self.active_cat,
            uploader=self.owner,
            file=pdf_old,
            original_filename='old_doc.pdf',
            file_size=pdf_old.size,
            file_extension='.pdf',
            mime_type='application/pdf',
            status=Document.Status.APPROVED,
            visibility=Document.Visibility.PUBLIC,
        )
        old_file_name = doc.file.name
        old_abs_path = os.path.join(TEST_PRIVATE_MEDIA, *old_file_name.split('/'))
        self.assertTrue(os.path.exists(old_abs_path))

        self.client.force_login(self.owner)
        new_docx = SimpleUploadedFile('new_version.docx', make_ooxml_bytes('word/document.xml'), content_type='application/octet-stream')
        with self.captureOnCommitCallbacks(execute=True):
            res = self.client.post(reverse('documents:edit', args=[doc.slug]), data={
                'title': 'Tài liệu đã cập nhật',
                'description': 'Phiên bản mới',
                'category': self.active_cat.pk,
                'visibility': Document.Visibility.PUBLIC,
                'file': new_docx,
                'status': Document.Status.APPROVED,  # Cố tình giữ approved -> phải bị reset về pending
            })
        self.assertRedirects(res, reverse('documents:detail', args=[doc.slug]))

        doc.refresh_from_db()
        self.assertEqual(doc.status, Document.Status.PENDING)
        self.assertEqual(doc.original_filename, 'new_version.docx')
        self.assertEqual(doc.file_extension, '.docx')
        self.assertNotEqual(doc.file.name, old_file_name)

        new_abs_path = os.path.join(TEST_PRIVATE_MEDIA, *doc.file.name.split('/'))
        self.assertTrue(os.path.exists(new_abs_path))
        self.assertFalse(os.path.exists(old_abs_path))

    def test_file_replacement_preserves_old_file_on_db_failure(self):
        """Nếu lưu DB thất bại khi thay tệp, tệp cũ được giữ nguyên và tệp mới orphan được dọn dẹp."""
        pdf_old = self._pdf('stable.pdf', b'%PDF-1.4\nstable\n')
        doc = Document.objects.create(
            title='Tài liệu ổn định',
            category=self.active_cat,
            uploader=self.owner,
            file=pdf_old,
            original_filename='stable.pdf',
            file_size=pdf_old.size,
            file_extension='.pdf',
            mime_type='application/pdf',
        )
        old_abs_path = os.path.join(TEST_PRIVATE_MEDIA, *doc.file.name.split('/'))
        self.client.force_login(self.owner)

        new_pdf = self._pdf('new_fail.pdf', b'%PDF-1.4\nnew fail\n')
        with patch.object(Document, 'save', side_effect=RuntimeError('Simulated DB failure')):
            res = self.client.post(reverse('documents:edit', args=[doc.slug]), data={
                'title': 'Thử thay đổi',
                'category': self.active_cat.pk,
                'visibility': Document.Visibility.PUBLIC,
                'file': new_pdf,
            })
        self.assertEqual(res.status_code, 200)
        # Tệp cũ vẫn còn nguyên vẹn
        self.assertTrue(os.path.exists(old_abs_path))

    def test_delete_document_get_confirms_and_post_deletes_db_and_file(self):
        """GET delete hiển thị xác nhận (không xóa); POST delete xóa bản ghi và tệp vật lý."""
        pdf = self._pdf('to_delete.pdf')
        doc = Document.objects.create(
            title='Tài liệu sắp xóa',
            category=self.active_cat,
            uploader=self.owner,
            file=pdf,
            original_filename='to_delete.pdf',
            file_size=pdf.size,
            file_extension='.pdf',
            mime_type='application/pdf',
        )
        abs_path = os.path.join(TEST_PRIVATE_MEDIA, *doc.file.name.split('/'))
        self.assertTrue(os.path.exists(abs_path))

        self.client.force_login(self.owner)
        get_res = self.client.get(reverse('documents:delete', args=[doc.slug]))
        self.assertEqual(get_res.status_code, 200)
        self.assertTrue(Document.objects.filter(pk=doc.pk).exists())
        self.assertTrue(os.path.exists(abs_path))

        with self.captureOnCommitCallbacks(execute=True):
            post_res = self.client.post(reverse('documents:delete', args=[doc.slug]))
        self.assertRedirects(post_res, reverse('documents:my_list'))
        self.assertFalse(Document.objects.filter(pk=doc.pk).exists())
        self.assertFalse(os.path.exists(abs_path))


@override_settings(PRIVATE_MEDIA_ROOT=TEST_PRIVATE_MEDIA, MEDIA_ROOT=TEST_PUBLIC_MEDIA)
class DocumentAuthorizationAndIntegrityTest(TestCase):
    """
    Kiểm thử phân quyền dựa trên permission `documents.can_view_restricted_document`
    và bảo toàn nội dung (reset status = pending khi sửa các trường quan trọng).
    """

    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(TEST_PRIVATE_MEDIA, ignore_errors=True)
        shutil.rmtree(TEST_PUBLIC_MEDIA, ignore_errors=True)

    def setUp(self):
        self.client = Client()
        call_command('setup_roles')
        self.mod_group = Group.objects.get(name='Moderators')

        self.owner = User.objects.create_user(
            username='doc_owner', email='doc_owner@example.com', password='Password123!'
        )
        self.other_user = User.objects.create_user(
            username='doc_other', email='doc_other@example.com', password='Password123!'
        )
        # Thành viên thuộc một Group nhưng CHƯA được cấp can_view_restricted_document
        self.no_perm_group = Group.objects.create(name='CustomReviewersNoPerm')
        self.moderator_no_perm = User.objects.create_user(
            username='mod_noperm', email='mod_noperm@example.com', password='Password123!'
        )
        self.moderator_no_perm.groups.add(self.no_perm_group)

        # Người dùng được cấp trực tiếp permission documents.can_view_restricted_document
        self.restricted_viewer = User.objects.create_user(
            username='perm_viewer', email='perm_viewer@example.com', password='Password123!'
        )
        perm = Permission.objects.get(codename='can_view_restricted_document', content_type__app_label='documents')
        self.restricted_viewer.user_permissions.add(perm)

        self.superuser = User.objects.create_superuser(
            username='super_viewer', email='super_viewer@example.com', password='Password123!'
        )

        self.cat1 = Category.objects.create(name='Danh mục Một', is_active=True)
        self.cat2 = Category.objects.create(name='Danh mục Hai', is_active=True)

        self.public_approved = self._make_doc('Tài liệu Công khai Duyệt', Document.Status.APPROVED, Document.Visibility.PUBLIC)
        self.private_approved = self._make_doc('Tài liệu Riêng tư Duyệt', Document.Status.APPROVED, Document.Visibility.PRIVATE)
        self.public_pending = self._make_doc('Tài liệu Chờ duyệt', Document.Status.PENDING, Document.Visibility.PUBLIC)
        self.public_rejected = self._make_doc('Tài liệu Từ chối', Document.Status.REJECTED, Document.Visibility.PUBLIC)

    def _make_doc(self, title, status, visibility):
        pdf = SimpleUploadedFile('sample.pdf', b'%PDF-1.4\n%test\n', content_type='application/pdf')
        return Document.objects.create(
            title=title,
            description='Mô tả ban đầu',
            category=self.cat1,
            uploader=self.owner,
            file=pdf,
            original_filename='sample.pdf',
            file_size=pdf.size,
            file_extension='.pdf',
            mime_type='application/pdf',
            status=status,
            visibility=visibility,
            rejection_reason='Thiếu trích dẫn' if status == Document.Status.REJECTED else '',
        )

    def test_guest_and_other_user_access_rules(self):
        """Guest và User khác chỉ xem được Public + Approved; bị 403 với Private/Pending/Rejected."""
        # Guest
        self.assertEqual(self.client.get(reverse('documents:detail', args=[self.public_approved.slug])).status_code, 200)
        self.assertEqual(self.client.get(reverse('documents:detail', args=[self.private_approved.slug])).status_code, 403)
        self.assertEqual(self.client.get(reverse('documents:detail', args=[self.public_pending.slug])).status_code, 403)
        self.assertEqual(self.client.get(reverse('documents:detail', args=[self.public_rejected.slug])).status_code, 403)

        # User khác
        self.client.force_login(self.other_user)
        self.assertEqual(self.client.get(reverse('documents:detail', args=[self.public_approved.slug])).status_code, 200)
        self.assertEqual(self.client.get(reverse('documents:detail', args=[self.private_approved.slug])).status_code, 403)
        self.assertEqual(self.client.get(reverse('documents:detail', args=[self.public_pending.slug])).status_code, 403)
        self.assertEqual(self.client.get(reverse('documents:detail', args=[self.public_rejected.slug])).status_code, 403)

    def test_uploader_can_view_own_restricted_documents(self):
        """Uploader xem được toàn bộ tài liệu Private/Pending/Rejected của chính mình."""
        self.client.force_login(self.owner)
        for doc in (self.public_approved, self.private_approved, self.public_pending, self.public_rejected):
            self.assertEqual(self.client.get(reverse('documents:detail', args=[doc.slug])).status_code, 200)

    def test_group_membership_alone_does_not_grant_restricted_access(self):
        """Thành viên Moderator Group nhưng chưa có permission can_view_restricted_document bị chặn (403)."""
        self.client.force_login(self.moderator_no_perm)
        self.assertEqual(self.client.get(reverse('documents:detail', args=[self.public_approved.slug])).status_code, 200)
        self.assertEqual(self.client.get(reverse('documents:detail', args=[self.private_approved.slug])).status_code, 403)
        self.assertEqual(self.client.get(reverse('documents:detail', args=[self.public_pending.slug])).status_code, 403)
        self.assertEqual(self.client.get(reverse('documents:detail', args=[self.public_rejected.slug])).status_code, 403)

        # Category Detail cũng áp dụng cùng quy tắc
        cat_res = self.client.get(reverse('categories:detail', args=[self.cat1.slug]))
        self.assertContains(cat_res, self.public_approved.title)
        self.assertNotContains(cat_res, self.private_approved.title)
        self.assertNotContains(cat_res, self.public_pending.title)
        self.assertNotContains(cat_res, self.public_rejected.title)

    def test_permission_holder_and_superuser_can_view_restricted_documents(self):
        """Người có permission can_view_restricted_document và Superuser xem được tài liệu bị giới hạn."""
        for account in (self.restricted_viewer, self.superuser):
            self.client.force_login(account)
            for doc in (self.public_approved, self.private_approved, self.public_pending, self.public_rejected):
                self.assertEqual(self.client.get(reverse('documents:detail', args=[doc.slug])).status_code, 200)

            cat_res = self.client.get(reverse('categories:detail', args=[self.cat1.slug]))
            self.assertContains(cat_res, self.public_approved.title)
            self.assertContains(cat_res, self.private_approved.title)
            self.assertContains(cat_res, self.public_pending.title)
            self.assertContains(cat_res, self.public_rejected.title)

    def test_content_integrity_resets_status_on_significant_changes_and_preserves_otherwise(self):
        """
        Thay đổi title/description/category/visibility hoặc file phải reset status về Pending;
        không có thay đổi quan trọng thì giữ nguyên status; POST status=approved bị từ chối.
        """
        self.client.force_login(self.owner)
        edit_url = reverse('documents:edit', args=[self.public_approved.slug])

        # 1. Không thay đổi gì (chỉ gửi lại đúng dữ liệu cũ + giả mạo status='rejected') -> giữ nguyên APPROVED
        res_no_change = self.client.post(edit_url, data={
            'title': self.public_approved.title,
            'description': self.public_approved.description,
            'category': self.cat1.pk,
            'visibility': Document.Visibility.PUBLIC,
            'status': Document.Status.REJECTED,
        })
        self.assertRedirects(res_no_change, reverse('documents:detail', args=[self.public_approved.slug]))
        self.public_approved.refresh_from_db()
        self.assertEqual(self.public_approved.status, Document.Status.APPROVED)

        # Kiểm tra lần lượt từng trường quan trọng: title, description, category, visibility
        field_mutations = [
            {'title': 'Tiêu đề đã chỉnh sửa'},
            {'description': 'Mô tả mới hoàn toàn'},
            {'category': self.cat2.pk},
            {'visibility': Document.Visibility.PRIVATE},
        ]
        for mutation in field_mutations:
            # Đặt lại status APPROVED trước mỗi lần kiểm tra
            Document.objects.filter(pk=self.public_approved.pk).update(
                status=Document.Status.APPROVED,
                rejection_reason='Lý do cũ'
            )
            self.public_approved.refresh_from_db()

            payload = {
                'title': self.public_approved.title,
                'description': self.public_approved.description,
                'category': self.public_approved.category_id,
                'visibility': self.public_approved.visibility,
                'status': Document.Status.APPROVED,  # Giả mạo giữ nguyên approved
            }
            payload.update(mutation)

            res = self.client.post(edit_url, data=payload)
            self.assertRedirects(res, reverse('documents:detail', args=[self.public_approved.slug]))
            self.public_approved.refresh_from_db()
            self.assertEqual(
                self.public_approved.status,
                Document.Status.PENDING,
                f"Thay đổi {list(mutation.keys())} phải reset status về PENDING"
            )
            self.assertEqual(self.public_approved.rejection_reason, '')


@override_settings(PRIVATE_MEDIA_ROOT=TEST_PRIVATE_MEDIA, MEDIA_ROOT=TEST_PUBLIC_MEDIA)
class ModerationSearchAndDownloadTest(TestCase):
    """Kiểm thử toàn diện Phase 4C: Kiểm duyệt, Tìm kiếm công khai và Protected Download."""

    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(TEST_PRIVATE_MEDIA, ignore_errors=True)
        shutil.rmtree(TEST_PUBLIC_MEDIA, ignore_errors=True)

    def setUp(self):
        self.client = Client()
        call_command('setup_roles')
        self.mod_group = Group.objects.get(name='Moderators')
        self.admin_group = Group.objects.get(name='Administrators')

        self.uploader = User.objects.create_user(
            username='uploader_4c', email='uploader_4c@example.com', password='Password123!', full_name='Nguyễn Tải Lên'
        )
        self.other_user = User.objects.create_user(
            username='other_4c', email='other_4c@example.com', password='Password123!'
        )
        self.moderator = User.objects.create_user(
            username='mod_4c', email='mod_4c@example.com', password='Password123!'
        )
        self.moderator.groups.add(self.mod_group)

        self.unauth_mod_group = Group.objects.create(name='EmptyModGroup')
        self.unauth_moderator = User.objects.create_user(
            username='unauth_mod_4c', email='unauth_mod_4c@example.com', password='Password123!'
        )
        self.unauth_moderator.groups.add(self.unauth_mod_group)

        self.admin_user = User.objects.create_user(
            username='admin_4c', email='admin_4c@example.com', password='Password123!', is_staff=True
        )
        self.admin_user.groups.add(self.admin_group)

        self.superuser = User.objects.create_superuser(
            username='super_4c', email='super_4c@example.com', password='Password123!'
        )

        self.cat_it = Category.objects.create(name='Công nghệ Thông tin', is_active=True)
        self.cat_math = Category.objects.create(name='Toán học', is_active=True)

        self.pub_app = self._create_doc(
            'Giáo trình Python Nâng cao', 'Hướng dẫn lập trình Python và Django', 'python_advanced.pdf',
            self.cat_it, Document.Status.APPROVED, Document.Visibility.PUBLIC, downloads_count=5
        )
        self.priv_app = self._create_doc(
            'Tài liệu Nội bộ Riêng tư', 'Nội dung mật công ty', 'secret_internal.pdf',
            self.cat_it, Document.Status.APPROVED, Document.Visibility.PRIVATE
        )
        self.pub_pend = self._create_doc(
            'Bài tập Giải tích Chờ duyệt', 'Đề cương ôn thi', 'giai_tich.pdf',
            self.cat_math, Document.Status.PENDING, Document.Visibility.PUBLIC
        )
        self.priv_pend = self._create_doc(
            'Ghi chú Riêng tư Chờ duyệt', 'Nháp cá nhân', 'private_draft.pdf',
            self.cat_math, Document.Status.PENDING, Document.Visibility.PRIVATE
        )
        self.pub_rej = self._create_doc(
            'Tài liệu Vi phạm Bị từ chối', 'Không đạt chuẩn', 'rejected_doc.pdf',
            self.cat_it, Document.Status.REJECTED, Document.Visibility.PUBLIC
        )

    def _create_doc(self, title, desc, orig_name, cat, status, visibility, downloads_count=0, uploader=None):
        pdf_bytes = b'%PDF-1.4\n%DocShare test content\n'
        f = SimpleUploadedFile(orig_name, pdf_bytes, content_type='application/pdf')
        return Document.objects.create(
            title=title,
            description=desc,
            category=cat,
            uploader=uploader or self.uploader,
            file=f,
            original_filename=orig_name,
            file_size=len(pdf_bytes),
            file_extension='.pdf',
            mime_type='application/pdf',
            status=status,
            visibility=visibility,
            downloads_count=downloads_count,
            rejection_reason='Không phù hợp' if status == Document.Status.REJECTED else '',
        )

    # --- 1. MODERATION TESTS ---

    def test_moderation_queue_access_control(self):
        """User thường và Moderator thiếu permission bị 403; Moderator/Admin/Superuser có permission vào được (200)."""
        queue_url = reverse('moderation:list')

        for denied_user in (self.other_user, self.unauth_moderator):
            self.client.force_login(denied_user)
            self.assertEqual(self.client.get(queue_url).status_code, 403)

        for allowed_user in (self.moderator, self.admin_user, self.superuser):
            self.client.force_login(allowed_user)
            res = self.client.get(queue_url)
            self.assertEqual(res.status_code, 200)
            self.assertContains(res, self.pub_pend.title)
            self.assertNotContains(res, self.pub_app.title)

    def test_approve_pending_document_preserves_visibility_and_records_audit(self):
        """Phê duyệt tài liệu Pending ghi nhận reviewed_by/reviewed_at và giữ nguyên visibility (Private vẫn Private)."""
        self.client.force_login(self.moderator)
        res = self.client.post(reverse('moderation:approve', args=[self.priv_pend.slug]))
        self.assertRedirects(res, reverse('moderation:list'))

        self.priv_pend.refresh_from_db()
        self.assertEqual(self.priv_pend.status, Document.Status.APPROVED)
        self.assertEqual(self.priv_pend.visibility, Document.Visibility.PRIVATE)
        self.assertEqual(self.priv_pend.reviewed_by, self.moderator)
        self.assertIsNotNone(self.priv_pend.reviewed_at)
        self.assertEqual(self.priv_pend.rejection_reason, '')

    def test_reject_pending_document_requires_reason_and_keeps_file(self):
        """Từ chối tài liệu bắt buộc nhập lý do hợp lệ, ghi audit và giữ nguyên tệp vật lý."""
        self.client.force_login(self.moderator)
        reject_url = reverse('moderation:reject', args=[self.pub_pend.slug])

        # Lý do rỗng/quá ngắn bị từ chối form
        res_empty = self.client.post(reject_url, data={'rejection_reason': 'abc'})
        self.assertEqual(res_empty.status_code, 200)
        self.pub_pend.refresh_from_db()
        self.assertEqual(self.pub_pend.status, Document.Status.PENDING)

        # Lý do hợp lệ -> chuyển sang REJECTED, tệp vật lý vẫn còn
        res_ok = self.client.post(reject_url, data={'rejection_reason': 'Tài liệu thiếu trang bìa và mục lục.'})
        self.assertRedirects(res_ok, reverse('moderation:list'))
        self.pub_pend.refresh_from_db()
        self.assertEqual(self.pub_pend.status, Document.Status.REJECTED)
        self.assertEqual(self.pub_pend.rejection_reason, 'Tài liệu thiếu trang bìa và mục lục.')
        self.assertEqual(self.pub_pend.reviewed_by, self.moderator)
        self.assertIsNotNone(self.pub_pend.reviewed_at)
        self.assertTrue(self.pub_pend.file.storage.exists(self.pub_pend.file.name))

    def test_uploader_cannot_self_approve_or_self_reject_even_with_permission(self):
        """Uploader có quyền moderation cũng không thể tự phê duyệt hoặc tự từ chối tài liệu của mình."""
        mod_own_doc = self._create_doc(
            'Tài liệu của chính Moderator', 'Mô tả', 'mod_own.pdf',
            self.cat_it, Document.Status.PENDING, Document.Visibility.PUBLIC, uploader=self.moderator
        )
        self.client.force_login(self.moderator)
        self.assertEqual(self.client.post(reverse('moderation:approve', args=[mod_own_doc.slug])).status_code, 403)
        self.assertEqual(
            self.client.post(reverse('moderation:reject', args=[mod_own_doc.slug]), data={'rejection_reason': 'Tự từ chối'}).status_code,
            403
        )
        mod_own_doc.refresh_from_db()
        self.assertEqual(mod_own_doc.status, Document.Status.PENDING)

    def test_non_pending_document_cannot_be_approved_or_rejected(self):
        """Tài liệu đã Approved hoặc Rejected không thể duyệt/từ chối lại qua action thông thường."""
        self.client.force_login(self.moderator)
        self.assertEqual(self.client.post(reverse('moderation:approve', args=[self.pub_rej.slug])).status_code, 400)
        self.assertEqual(
            self.client.post(reverse('moderation:reject', args=[self.pub_app.slug]), data={'rejection_reason': 'Lý do hợp lệ'}).status_code,
            400
        )

    def test_content_edit_clears_moderation_audit_fields(self):
        """Khi Uploader sửa nội dung quan trọng trên tài liệu đã duyệt, status về Pending và xóa reviewed_by/reviewed_at."""
        self.client.force_login(self.moderator)
        self.client.post(reverse('moderation:approve', args=[self.pub_pend.slug]))
        self.pub_pend.refresh_from_db()
        self.assertIsNotNone(self.pub_pend.reviewed_by)
        self.assertIsNotNone(self.pub_pend.reviewed_at)

        self.client.force_login(self.uploader)
        self.client.post(reverse('documents:edit', args=[self.pub_pend.slug]), data={
            'title': 'Bài tập Giải tích Đã sửa',
            'description': self.pub_pend.description,
            'category': self.pub_pend.category_id,
            'visibility': self.pub_pend.visibility,
        })
        self.pub_pend.refresh_from_db()
        self.assertEqual(self.pub_pend.status, Document.Status.PENDING)
        self.assertIsNone(self.pub_pend.reviewed_by)
        self.assertIsNone(self.pub_pend.reviewed_at)

    # --- 2. PUBLIC LISTING & SEARCH TESTS ---

    def test_public_listing_and_search_never_expose_restricted_documents(self):
        """Trang công khai và tìm kiếm chỉ trả về tài liệu Public + Approved."""
        for url in (reverse('documents:public_list'), reverse('documents:search')):
            res = self.client.get(url)
            self.assertEqual(res.status_code, 200)
            self.assertContains(res, self.pub_app.title)
            self.assertNotContains(res, self.priv_app.title)
            self.assertNotContains(res, self.pub_pend.title)
            self.assertNotContains(res, self.pub_rej.title)

    def test_search_by_title_description_filename_and_filters_sorting_pagination(self):
        """Kiểm tra tìm kiếm theo tiêu đề, mô tả, tên tệp gốc, lọc danh mục/định dạng, sắp xếp và phân trang."""
        search_url = reverse('documents:search')

        # Tìm theo title
        self.assertContains(self.client.get(search_url, {'q': 'Python Nâng cao'}), self.pub_app.title)
        # Tìm theo description
        self.assertContains(self.client.get(search_url, {'q': 'lập trình Python'}), self.pub_app.title)
        # Tìm theo original_filename
        self.assertContains(self.client.get(search_url, {'q': 'python_advanced'}), self.pub_app.title)
        # Tìm từ khóa của tài liệu Private/Pending -> không được xuất hiện
        self.assertNotContains(self.client.get(search_url, {'q': 'secret_internal'}), self.priv_app.title)
        self.assertNotContains(self.client.get(search_url, {'q': 'Giải tích'}), self.pub_pend.title)

        # Lọc theo danh mục & định dạng
        res_cat = self.client.get(search_url, {'category': self.cat_math.slug})
        self.assertNotContains(res_cat, self.pub_app.title)
        res_ext = self.client.get(search_url, {'ext': '.docx'})
        self.assertNotContains(res_ext, self.pub_app.title)

        # Tạo thêm 13 tài liệu Public+Approved để kiểm tra phân trang (12 item/trang)
        for i in range(13):
            self._create_doc(
                f'Tài liệu Phân trang {i:02d}', 'Mô tả', f'page_{i}.pdf',
                self.cat_it, Document.Status.APPROVED, Document.Visibility.PUBLIC
            )
        page1 = self.client.get(reverse('documents:public_list'), {'sort': 'title'})
        self.assertEqual(len(page1.context['documents']), 12)
        page2 = self.client.get(reverse('documents:public_list'), {'sort': 'title', 'page': 2})
        self.assertEqual(len(page2.context['documents']), 2)

    # --- 3. PROTECTED DOWNLOAD TESTS ---

    def test_guest_and_user_download_authorization_and_tracking(self):
        """Guest và User tải được Public+Approved (FileResponse, attachment, nosniff, ghi nhận Download & counter)."""
        # Guest tải Public+Approved
        url_pub = reverse('documents:download', args=[self.pub_app.slug])
        res = self.client.get(url_pub)
        self.assertEqual(res.status_code, 200)
        self.assertIsInstance(res, FileResponse)
        self.assertIn('attachment', res['Content-Disposition'])
        self.assertIn('python_advanced.pdf', res['Content-Disposition'])
        self.assertEqual(res['X-Content-Type-Options'], 'nosniff')
        # Đọc hết stream và đóng file handle trực tiếp (không gọi res.close() để tránh fire request_finished giữa TestCase transaction)
        b''.join(res.streaming_content)
        for closer in getattr(res, '_resource_closers', []):
            closer()

        self.pub_app.refresh_from_db()
        self.assertEqual(self.pub_app.downloads_count, 6)
        guest_dl = Download.objects.filter(document=self.pub_app).first()
        self.assertIsNotNone(guest_dl)
        self.assertIsNone(guest_dl.user)

        # Guest bị chặn với Private/Pending/Rejected
        for restricted in (self.priv_app, self.pub_pend, self.pub_rej):
            dl_before = Download.objects.filter(document=restricted).count()
            r = self.client.get(reverse('documents:download', args=[restricted.slug]))
            self.assertEqual(r.status_code, 403)
            self.assertEqual(Download.objects.filter(document=restricted).count(), dl_before)

        # User khác tải Public+Approved -> Download.user = other_user
        self.client.force_login(self.other_user)
        res_user = self.client.get(url_pub)
        self.assertEqual(res_user.status_code, 200)
        b''.join(res_user.streaming_content)
        for closer in getattr(res_user, '_resource_closers', []):
            closer()
        user_dl = Download.objects.filter(document=self.pub_app, user=self.other_user).first()
        self.assertIsNotNone(user_dl)

        # User khác bị chặn tải Private/Pending/Rejected
        for restricted in (self.priv_app, self.pub_pend, self.pub_rej):
            self.assertEqual(self.client.get(reverse('documents:download', args=[restricted.slug])).status_code, 403)

    def test_restricted_download_permissions_and_profile_stats(self):
        """Uploader, Moderator có quyền, Admin có quyền và Superuser tải được tài liệu bị giới hạn; Moderator thiếu quyền bị 403."""
        # Moderator thiếu quyền bị 403
        self.client.force_login(self.unauth_moderator)
        self.assertEqual(self.client.get(reverse('documents:download', args=[self.priv_app.slug])).status_code, 403)

        # Uploader, Moderator hợp lệ, Admin hợp lệ, Superuser đều tải được Private/Pending/Rejected
        for actor in (self.uploader, self.moderator, self.admin_user, self.superuser):
            self.client.force_login(actor)
            for doc in (self.priv_app, self.pub_pend, self.pub_rej):
                r = self.client.get(reverse('documents:download', args=[doc.slug]))
                self.assertEqual(r.status_code, 200)
                b''.join(r.streaming_content)
                for closer in getattr(r, '_resource_closers', []):
                    closer()

        # Kiểm tra thống kê thực tế trên trang profile của uploader và moderator
        self.client.force_login(self.uploader)
        prof_uploader = self.client.get(reverse('accounts:profile'))
        self.assertEqual(prof_uploader.context['stats']['uploaded_documents'], 5)
        self.assertGreaterEqual(prof_uploader.context['stats']['downloads_received'], 12)
        self.assertEqual(prof_uploader.context['stats']['downloads_made'], 3)

    def test_missing_physical_file_returns_safe_404_without_recording_download(self):
        """Nếu tệp vật lý bị thiếu trên đĩa, trả về lỗi an toàn 404, không tạo Download và không tăng counter."""
        # Xóa tệp vật lý nhưng giữ bản ghi DB
        self.pub_app.file.storage.delete(self.pub_app.file.name)
        count_before = self.pub_app.downloads_count
        dl_before = Download.objects.filter(document=self.pub_app).count()

        res = self.client.get(reverse('documents:download', args=[self.pub_app.slug]))
        self.assertEqual(res.status_code, 404)
        self.assertNotContains(res, TEST_PRIVATE_MEDIA, status_code=404)

        self.pub_app.refresh_from_db()
        self.assertEqual(self.pub_app.downloads_count, count_before)
        self.assertEqual(Download.objects.filter(document=self.pub_app).count(), dl_before)


@override_settings(PRIVATE_MEDIA_ROOT=TEST_PRIVATE_MEDIA, MEDIA_ROOT=TEST_PUBLIC_MEDIA)
class FavoriteManagementTest(TestCase):
    """Kiểm thử toàn diện Phase 5A: Model Favorite, phân quyền, idempotency, giao diện và thống kê hồ sơ."""

    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(TEST_PRIVATE_MEDIA, ignore_errors=True)
        shutil.rmtree(TEST_PUBLIC_MEDIA, ignore_errors=True)

    def setUp(self):
        self.client = Client()
        self.user_a = User.objects.create_user(
            username='fav_user_a', email='fav_a@example.com', password='Password123!'
        )
        self.user_b = User.objects.create_user(
            username='fav_user_b', email='fav_b@example.com', password='Password123!'
        )
        self.category = Category.objects.create(name='Khoa học Máy tính', is_active=True)

        self.pub_approved = self._make_doc('Tài liệu Công khai Duyệt', Document.Status.APPROVED, Document.Visibility.PUBLIC)
        self.priv_approved = self._make_doc('Tài liệu Riêng tư', Document.Status.APPROVED, Document.Visibility.PRIVATE)
        self.pub_pending = self._make_doc('Tài liệu Chờ duyệt', Document.Status.PENDING, Document.Visibility.PUBLIC)
        self.pub_rejected = self._make_doc('Tài liệu Từ chối', Document.Status.REJECTED, Document.Visibility.PUBLIC)

    def _make_doc(self, title, status, visibility):
        pdf = SimpleUploadedFile('fav.pdf', b'%PDF-1.4\n%fav\n', content_type='application/pdf')
        return Document.objects.create(
            title=title,
            description='Mô tả',
            category=self.category,
            uploader=self.user_a,
            file=pdf,
            original_filename='fav.pdf',
            file_size=pdf.size,
            file_extension='.pdf',
            mime_type='application/pdf',
            status=status,
            visibility=visibility,
        )

    def test_favorite_model_creation_unique_constraint_and_ordering(self):
        """Tạo Favorite thành công, UniqueConstraint chặn trùng lặp và sắp xếp mới nhất trước."""
        fav1 = Favorite.objects.create(user=self.user_a, document=self.pub_approved)
        self.assertEqual(fav1.user, self.user_a)
        self.assertEqual(fav1.document, self.pub_approved)

        with self.assertRaises(IntegrityError), transaction.atomic():
            Favorite.objects.create(user=self.user_a, document=self.pub_approved)

        Favorite.objects.filter(pk=fav1.pk).update(created_at=timezone.now() - timedelta(minutes=5))
        doc2 = self._make_doc('Tài liệu Thứ hai', Document.Status.APPROVED, Document.Visibility.PUBLIC)
        fav2 = Favorite.objects.create(user=self.user_a, document=doc2)
        ordered = list(Favorite.objects.filter(user=self.user_a))
        self.assertEqual(ordered, [fav2, fav1])

    def test_favorite_authorization_and_http_methods(self):
        """Guest bị chuyển về login; GET trả về 405; không thể yêu thích Private/Pending/Rejected."""
        add_url = reverse('documents:favorite_add', args=[self.pub_approved.slug])
        rem_url = reverse('documents:favorite_remove', args=[self.pub_approved.slug])

        # Guest không được thêm/xóa
        self.assertRedirects(self.client.post(add_url), f"{reverse('accounts:login')}?next={add_url}")
        self.assertRedirects(self.client.post(rem_url), f"{reverse('accounts:login')}?next={rem_url}")

        # User đăng nhập không được dùng GET
        self.client.force_login(self.user_b)
        self.assertEqual(self.client.get(add_url).status_code, 405)
        self.assertEqual(self.client.get(rem_url).status_code, 405)

        # User không thể yêu thích Private, Pending, Rejected
        for restricted in (self.priv_approved, self.pub_pending, self.pub_rejected):
            res = self.client.post(reverse('documents:favorite_add', args=[restricted.slug]))
            self.assertEqual(res.status_code, 403)
            self.assertFalse(Favorite.objects.filter(user=self.user_b, document=restricted).exists())

        # User (và cả owner) yêu thích được Public + Approved
        res_ok = self.client.post(add_url)
        self.assertRedirects(res_ok, reverse('documents:detail', args=[self.pub_approved.slug]))
        self.assertTrue(Favorite.objects.filter(user=self.user_b, document=self.pub_approved).exists())

    def test_favorite_idempotency_safe_remove_and_user_isolation(self):
        """Thêm lặp lại idempotent; xóa bản ghi không tồn tại an toàn; User A không xóa được Favorite của User B."""
        add_url = reverse('documents:favorite_add', args=[self.pub_approved.slug])
        rem_url = reverse('documents:favorite_remove', args=[self.pub_approved.slug])

        self.client.force_login(self.user_b)
        self.client.post(add_url)
        self.client.post(add_url)  # Gọi lần 2 không lỗi, vẫn chỉ có 1 bản ghi
        self.assertEqual(Favorite.objects.filter(user=self.user_b, document=self.pub_approved).count(), 1)

        # User A xóa -> không ảnh hưởng Favorite của User B, và không lỗi dù User A chưa favorite
        self.client.force_login(self.user_a)
        res_a = self.client.post(rem_url)
        self.assertRedirects(res_a, reverse('documents:detail', args=[self.pub_approved.slug]))
        self.assertTrue(Favorite.objects.filter(user=self.user_b, document=self.pub_approved).exists())

    def test_status_change_hides_from_favorite_list_and_profile_count_without_deleting_record(self):
        """Khi tài liệu chuyển thành Pending/Rejected, bản ghi Favorite được giữ nhưng ẩn khỏi danh sách và thống kê."""
        Favorite.objects.create(user=self.user_b, document=self.pub_approved)
        self.client.force_login(self.user_b)

        # Ban đầu hiển thị 1 trong danh sách và hồ sơ
        self.assertContains(self.client.get(reverse('accounts:favorites')), self.pub_approved.title)
        self.assertEqual(self.client.get(reverse('accounts:profile')).context['stats']['favorite_documents'], 1)

        # Tài liệu chuyển về Pending -> ẩn khỏi danh sách & hồ sơ, nhưng bản ghi Favorite trong DB vẫn còn
        self.pub_approved.status = Document.Status.PENDING
        self.pub_approved.save()

        fav_res = self.client.get(reverse('accounts:favorites'))
        self.assertNotContains(fav_res, self.pub_approved.title)
        self.assertContains(fav_res, 'Chưa có tài liệu yêu thích nào')
        self.assertEqual(self.client.get(reverse('accounts:profile')).context['stats']['favorite_documents'], 0)
        self.assertTrue(Favorite.objects.filter(user=self.user_b, document=self.pub_approved).exists())

        # Người dùng vẫn có thể tự xóa Favorite cũ thuộc về mình dù tài liệu đã bị giới hạn
        rem_res = self.client.post(reverse('documents:favorite_remove', args=[self.pub_approved.slug]))
        self.assertEqual(rem_res.status_code, 302)
        self.assertFalse(Favorite.objects.filter(user=self.user_b, document=self.pub_approved).exists())

    def test_favorite_ui_state_and_pagination(self):
        """Kiểm tra nút yêu thích trên giao diện, empty state và phân trang danh sách yêu thích (12/trang)."""
        # Guest thấy nút đăng nhập để yêu thích
        detail_url = reverse('documents:detail', args=[self.pub_approved.slug])
        self.assertContains(self.client.get(detail_url), 'Đăng nhập để yêu thích')

        # User B thấy nút Thêm vào yêu thích -> sau khi thêm thấy Đã yêu thích (Bỏ lưu)
        self.client.force_login(self.user_b)
        self.assertContains(self.client.get(detail_url), 'Thêm vào yêu thích')
        self.client.post(reverse('documents:favorite_add', args=[self.pub_approved.slug]))
        self.assertContains(self.client.get(detail_url), 'Đã yêu thích (Bỏ lưu)')

        # Tạo thêm 13 tài liệu và favorite tất cả (tổng 14) để kiểm tra phân trang 12/trang
        for i in range(13):
            d = self._make_doc(f'Tài liệu Fav {i:02d}', Document.Status.APPROVED, Document.Visibility.PUBLIC)
            Favorite.objects.create(user=self.user_b, document=d)

        fav_page1 = self.client.get(reverse('accounts:favorites'))
        self.assertEqual(len(fav_page1.context['favorites']), 12)
        fav_page2 = self.client.get(reverse('accounts:favorites'), {'page': 2})
        self.assertEqual(len(fav_page2.context['favorites']), 2)

    def test_public_list_and_search_authenticated_mysql_1235_regression(self):
        """
        Hồi quy MySQL Error 1235 (LIMIT & IN/ALL/ANY/SOME subquery):
        GET /documents/ và /documents/search/ khi đã đăng nhập với nhiều bản ghi, phân trang,
        tìm kiếm, lọc danh mục/định dạng, sắp xếp và kiểm tra trạng thái rỗng.
        """
        public_url = reverse('documents:public_list')
        search_url = reverse('documents:search')

        # 1. Trạng thái chưa có tài liệu công khai đã duyệt nào -> HTTP 200
        self.pub_approved.delete()
        self.client.force_login(self.user_b)
        empty_res = self.client.get(public_url)
        self.assertEqual(empty_res.status_code, 200)
        self.assertEqual(len(empty_res.context['documents']), 0)
        self.assertContains(empty_res, 'Không tìm thấy tài liệu phù hợp')

        # 2. Tạo 15 tài liệu Public + Approved thuộc 2 danh mục và 2 định dạng (.pdf, .txt)
        other_cat = Category.objects.create(name='Mạng & Bảo mật 1235', is_active=True)
        txt_file = SimpleUploadedFile('note1235.txt', b'Hello regression 1235', content_type='text/plain')
        created_docs = []
        base_time = timezone.now() - timedelta(minutes=30)
        for i in range(15):
            use_txt = (i == 14)
            cat = other_cat if i % 2 == 1 else self.category
            doc = Document.objects.create(
                title=f'Tài liệu Khám phá {i:02d}' if not use_txt else 'Ghi chú Text Tìm kiếm Đặc biệt',
                description=f'Mô tả chuyên đề {i:02d}',
                category=cat,
                uploader=self.user_a,
                file=txt_file if use_txt else SimpleUploadedFile(f'doc_{i}.pdf', b'%PDF-1.4\n%reg\n', content_type='application/pdf'),
                original_filename='note1235.txt' if use_txt else f'doc_{i}.pdf',
                file_size=21,
                file_extension='.txt' if use_txt else '.pdf',
                mime_type='text/plain' if use_txt else 'application/pdf',
                status=Document.Status.APPROVED,
                visibility=Document.Visibility.PUBLIC,
                downloads_count=100 - i,
            )
            Document.objects.filter(pk=doc.pk).update(created_at=base_time + timedelta(minutes=i))
            created_docs.append(doc)

        # Yêu thích 1 tài liệu ở trang 1 (newest = index 14) và 1 tài liệu ở trang 2 (index 0)
        fav_page1_doc = created_docs[14]
        fav_page2_doc = created_docs[0]
        Favorite.objects.create(user=self.user_b, document=fav_page1_doc)
        Favorite.objects.create(user=self.user_b, document=fav_page2_doc)

        # 3. GET /documents/ khi đã đăng nhập: trang 1 (12 tài liệu) & trang 2 (3 tài liệu)
        res_p1 = self.client.get(public_url)
        self.assertEqual(res_p1.status_code, 200)
        self.assertEqual(len(res_p1.context['documents']), 12)
        self.assertEqual(res_p1.context['favorited_doc_ids'], {fav_page1_doc.pk})
        self.assertNotContains(res_p1, self.priv_approved.title)
        self.assertNotContains(res_p1, self.pub_pending.title)
        self.assertNotContains(res_p1, self.pub_rejected.title)

        res_p2 = self.client.get(public_url, {'page': 2})
        self.assertEqual(res_p2.status_code, 200)
        self.assertEqual(len(res_p2.context['documents']), 3)
        self.assertEqual(res_p2.context['favorited_doc_ids'], {fav_page2_doc.pk})

        # 4. Tìm kiếm theo tiêu đề / tên tệp, lọc danh mục, định dạng, sắp xếp và /documents/search/
        res_search = self.client.get(search_url, {'q': 'Đặc biệt', 'category': self.category.slug, 'ext': '.txt'})
        self.assertEqual(res_search.status_code, 200)
        self.assertEqual([d.pk for d in res_search.context['documents']], [fav_page1_doc.pk])
        self.assertEqual(res_search.context['favorited_doc_ids'], {fav_page1_doc.pk})

        res_file_q = self.client.get(public_url, {'q': 'note1235.txt', 'sort': 'downloads'})
        self.assertEqual(res_file_q.status_code, 200)
        self.assertEqual([d.pk for d in res_file_q.context['documents']], [fav_page1_doc.pk])

        res_cat = self.client.get(public_url, {'category': other_cat.slug, 'sort': 'title'})
        self.assertEqual(res_cat.status_code, 200)
        self.assertEqual(len(res_cat.context['documents']), 7)
        titles = [d.title for d in res_cat.context['documents']]
        self.assertEqual(titles, sorted(titles))

        # 5. Guest GET /documents/ hoạt động bình thường, không lộ Private/Pending/Rejected
        self.client.logout()
        guest_res = self.client.get(public_url)
        self.assertEqual(guest_res.status_code, 200)
        self.assertEqual(len(guest_res.context['documents']), 12)
        self.assertEqual(guest_res.context['favorited_doc_ids'], set())
        self.assertNotContains(guest_res, self.priv_approved.title)
        self.assertNotContains(guest_res, self.pub_pending.title)
        self.assertNotContains(guest_res, self.pub_rejected.title)


@override_settings(PRIVATE_MEDIA_ROOT=TEST_PRIVATE_MEDIA, MEDIA_ROOT=TEST_PUBLIC_MEDIA)
class RatingAndReportManagementTest(TestCase):
    """Kiểm thử toàn diện Phase 5C: Ratings (1-5 sao, ORM aggregate) và Reports (Document/Comment, Moderation)."""

    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(TEST_PRIVATE_MEDIA, ignore_errors=True)
        shutil.rmtree(TEST_PUBLIC_MEDIA, ignore_errors=True)

    def setUp(self):
        self.client = Client()
        call_command('setup_roles')
        self.mod_group = Group.objects.get(name='Moderators')
        self.admin_group = Group.objects.get(name='Administrators')

        self.owner = User.objects.create_user(username='rr_owner', email='rr_owner@example.com', password='Password123!')
        self.user_a = User.objects.create_user(username='rr_user_a', email='rr_a@example.com', password='Password123!')
        self.user_b = User.objects.create_user(username='rr_user_b', email='rr_b@example.com', password='Password123!')
        self.moderator = User.objects.create_user(username='rr_mod', email='rr_mod@example.com', password='Password123!')
        self.moderator.groups.add(self.mod_group)
        self.admin_user = User.objects.create_user(username='rr_admin', email='rr_admin@example.com', password='Password123!', is_staff=True)
        self.admin_user.groups.add(self.admin_group)
        self.superuser = User.objects.create_superuser(username='rr_super', email='rr_super@example.com', password='Password123!')

        self.category = Category.objects.create(name='Mạng Máy tính', is_active=True)
        self.pub_app = self._make_doc('Tài liệu Công khai Duyệt', Document.Status.APPROVED, Document.Visibility.PUBLIC)
        self.priv_app = self._make_doc('Tài liệu Riêng tư', Document.Status.APPROVED, Document.Visibility.PRIVATE)
        self.pub_pend = self._make_doc('Tài liệu Chờ duyệt', Document.Status.PENDING, Document.Visibility.PUBLIC)
        self.pub_rej = self._make_doc('Tài liệu Từ chối', Document.Status.REJECTED, Document.Visibility.PUBLIC)

        self.visible_cmt = Comment.objects.create(user=self.owner, document=self.pub_app, content='Bình luận công khai', is_visible=True)
        self.hidden_cmt = Comment.objects.create(user=self.owner, document=self.pub_app, content='Bình luận bị ẩn', is_visible=False)

    def _make_doc(self, title, status, visibility):
        pdf = SimpleUploadedFile('rr.pdf', b'%PDF-1.4\n%rr\n', content_type='application/pdf')
        return Document.objects.create(
            title=title,
            description='Mô tả',
            category=self.category,
            uploader=self.owner,
            file=pdf,
            original_filename='rr.pdf',
            file_size=pdf.size,
            file_extension='.pdf',
            mime_type='application/pdf',
            status=status,
            visibility=visibility,
        )

    # --- RATINGS TESTS ---

    def test_rating_authorization_boundaries_and_validation(self):
        """Guest bị chuyển về login; GET 405; chặn đánh giá Private/Pending/Rejected/own doc; validate 1-5."""
        add_url = reverse('documents:rating_add', args=[self.pub_app.slug])
        del_url = reverse('documents:rating_delete', args=[self.pub_app.slug])

        # Guest không thể đánh giá
        self.assertRedirects(self.client.post(add_url, {'score': 5}), f"{reverse('accounts:login')}?next={add_url}")

        # Uploader không thể tự đánh giá tài liệu của mình
        self.client.force_login(self.owner)
        self.assertEqual(self.client.post(add_url, {'score': 5}).status_code, 403)

        # User A không thể dùng GET
        self.client.force_login(self.user_a)
        self.assertEqual(self.client.get(add_url).status_code, 405)
        self.assertEqual(self.client.get(del_url).status_code, 405)

        # Không thể đánh giá Private, Pending, Rejected
        for restricted in (self.priv_app, self.pub_pend, self.pub_rej):
            self.assertEqual(
                self.client.post(reverse('documents:rating_add', args=[restricted.slug]), {'score': 4}).status_code,
                403
            )

        # Điểm 0, 6, không phải số nguyên bị từ chối (400)
        for bad_score in (0, 6, 'abc', ''):
            self.assertEqual(self.client.post(add_url, {'score': bad_score}).status_code, 400)
        self.assertEqual(Rating.objects.count(), 0)

        # Điểm 1 và 5 hợp lệ; gửi lần 2 cập nhật bản ghi hiện có (không trùng)
        self.assertRedirects(self.client.post(add_url, {'score': 1}), reverse('documents:detail', args=[self.pub_app.slug]))
        self.assertEqual(Rating.objects.get(user=self.user_a, document=self.pub_app).score, 1)

        self.assertRedirects(
            self.client.post(reverse('documents:rating_update', args=[self.pub_app.slug]), {'score': 5}),
            reverse('documents:detail', args=[self.pub_app.slug])
        )
        self.assertEqual(Rating.objects.filter(user=self.user_a, document=self.pub_app).count(), 1)
        self.assertEqual(Rating.objects.get(user=self.user_a, document=self.pub_app).score, 5)

        # Ràng buộc DB UniqueConstraint
        with self.assertRaises(IntegrityError), transaction.atomic():
            Rating.objects.create(user=self.user_a, document=self.pub_app, score=3)

    def test_rating_isolation_aggregation_and_restricted_hiding(self):
        """User A không sửa/xóa được Rating của User B; tính trung bình/số lượng chuẩn; ẩn khi tài liệu bị giới hạn."""
        Rating.objects.create(user=self.user_a, document=self.pub_app, score=5)
        Rating.objects.create(user=self.user_b, document=self.pub_app, score=3)

        # Kiểm tra trung bình = 4.0, tổng = 2 trên trang chi tiết
        detail_url = reverse('documents:detail', args=[self.pub_app.slug])
        res = self.client.get(detail_url)
        self.assertEqual(res.context['rating_stats']['average'], 4.0)
        self.assertEqual(res.context['rating_stats']['count'], 2)

        # User A xóa đánh giá của mình -> không ảnh hưởng User B
        self.client.force_login(self.user_a)
        self.client.post(reverse('documents:rating_delete', args=[self.pub_app.slug]))
        self.assertFalse(Rating.objects.filter(user=self.user_a, document=self.pub_app).exists())
        self.assertTrue(Rating.objects.filter(user=self.user_b, document=self.pub_app).exists())

        # Khi tài liệu chuyển sang Pending -> ẩn thống kê đánh giá công khai
        Document.objects.filter(pk=self.pub_app.pk).update(status=Document.Status.PENDING)
        self.client.force_login(self.owner)
        res_pending = self.client.get(detail_url)
        self.assertIsNone(res_pending.context['rating_stats'])

    # --- REPORTS TESTS ---

    def test_report_target_integrity_and_duplicate_constraints(self):
        """Mỗi Report phải gắn đúng 1 mục tiêu (CheckConstraint & clean()); chặn báo cáo trùng lặp."""
        # Cả 2 mục tiêu đều NULL -> lỗi
        r_none = Report(reporter=self.user_a, reason=Report.Reason.SPAM)
        with self.assertRaises(ValidationError):
            r_none.clean()
        with self.assertRaises(IntegrityError), transaction.atomic():
            r_none.save()

        # Cả 2 mục tiêu đều có giá trị -> lỗi
        r_both = Report(reporter=self.user_a, document=self.pub_app, comment=self.visible_cmt, reason=Report.Reason.SPAM)
        with self.assertRaises(ValidationError):
            r_both.clean()
        with self.assertRaises(IntegrityError), transaction.atomic():
            r_both.save()

        # Báo cáo trùng cùng tài liệu -> UniqueConstraint chặn
        Report.objects.create(reporter=self.user_a, document=self.pub_app, reason=Report.Reason.SPAM)
        with self.assertRaises(IntegrityError), transaction.atomic():
            Report.objects.create(reporter=self.user_a, document=self.pub_app, reason=Report.Reason.OTHER)

        # Nhưng cùng user_a vẫn có thể báo cáo 1 comment khác (document=NULL)
        Report.objects.create(reporter=self.user_a, comment=self.visible_cmt, reason=Report.Reason.SPAM)
        with self.assertRaises(IntegrityError), transaction.atomic():
            Report.objects.create(reporter=self.user_a, comment=self.visible_cmt, reason=Report.Reason.OTHER)

    def test_report_submission_rules_and_anti_forgery(self):
        """Kiểm tra phân quyền gửi báo cáo cho Document/Comment, chống tự báo cáo và chống giả mạo trường hệ thống."""
        rep_doc_url = reverse('reports:report_document', args=[self.pub_app.slug])
        rep_cmt_url = reverse('reports:report_comment', args=[self.visible_cmt.pk])

        # Guest bị chuyển về login
        self.assertRedirects(self.client.post(rep_doc_url, {'reason': 'spam'}), f"{reverse('accounts:login')}?next={rep_doc_url}")

        # Owner không thể tự báo cáo tài liệu hoặc bình luận của mình
        self.client.force_login(self.owner)
        self.assertEqual(self.client.post(rep_doc_url, {'reason': 'spam'}).status_code, 403)
        self.assertEqual(self.client.post(rep_cmt_url, {'reason': 'spam'}).status_code, 403)

        # User A không thể báo cáo tài liệu bị giới hạn hoặc bình luận bị ẩn
        self.client.force_login(self.user_a)
        for restricted in (self.priv_app, self.pub_pend, self.pub_rej):
            self.assertEqual(
                self.client.post(reverse('reports:report_document', args=[restricted.slug]), {'reason': 'spam'}).status_code,
                403
            )
        self.assertEqual(
            self.client.post(reverse('reports:report_comment', args=[self.hidden_cmt.pk]), {'reason': 'spam'}).status_code,
            403
        )

        # Gửi báo cáo hợp lệ kèm payload giả mạo reporter, status, reviewed_by, resolution_note
        res = self.client.post(rep_doc_url, data={
            'reason': Report.Reason.COPYRIGHT_VIOLATION,
            'description': 'Tài liệu sao chép trái phép',
            'reporter': self.user_b.pk,
            'status': Report.Status.RESOLVED,
            'reviewed_by': self.superuser.pk,
            'resolution_note': 'Tự duyệt báo cáo',
        })
        self.assertRedirects(res, reverse('documents:detail', args=[self.pub_app.slug]))

        rep = Report.objects.get(reporter=self.user_a, document=self.pub_app)
        self.assertEqual(rep.status, Report.Status.PENDING)
        self.assertIsNone(rep.reviewed_by)
        self.assertIsNone(rep.reviewed_at)
        self.assertEqual(rep.resolution_note, '')

        # Gửi lại lần 2 (trùng) -> không tạo bản ghi thứ 2
        self.client.post(rep_doc_url, data={'reason': Report.Reason.SPAM})
        self.assertEqual(Report.objects.filter(reporter=self.user_a, document=self.pub_app).count(), 1)

        # Báo cáo bình luận hiển thị thành công
        res_cmt = self.client.post(rep_cmt_url, data={'reason': Report.Reason.INAPPROPRIATE_CONTENT, 'description': 'Ngôn từ xấu'})
        self.assertRedirects(res_cmt, reverse('documents:detail', args=[self.pub_app.slug]))
        self.assertTrue(Report.objects.filter(reporter=self.user_a, comment=self.visible_cmt).exists())

    def test_report_history_isolation_and_moderation_workflow(self):
        """User A không xem được báo cáo của User B; chỉ người có can_manage_report xử lý được; xử lý không tự sửa nội dung gốc."""
        rep_a = Report.objects.create(reporter=self.user_a, document=self.pub_app, reason=Report.Reason.SPAM, description='Báo cáo của A')
        rep_b = Report.objects.create(reporter=self.user_b, comment=self.visible_cmt, reason=Report.Reason.OTHER, description='Báo cáo của B')

        # Lịch sử cá nhân chỉ hiển thị báo cáo của chính mình
        self.client.force_login(self.user_a)
        hist_a = self.client.get(reverse('accounts:reports'))
        self.assertContains(hist_a, self.pub_app.title)
        self.assertNotContains(hist_a, 'Bình luận công khai')

        # User thường không truy cập được trang quản lý báo cáo (403)
        self.assertEqual(self.client.get(reverse('reports:list')).status_code, 403)
        self.assertEqual(self.client.get(reverse('reports:detail', args=[rep_a.pk])).status_code, 403)
        self.assertEqual(
            self.client.post(reverse('reports:update', args=[rep_a.pk]), {'status': Report.Status.RESOLVED}).status_code,
            403
        )

        # Moderator, Admin, Superuser đều xem và cập nhật được
        for actor in (self.moderator, self.admin_user, self.superuser):
            self.client.force_login(actor)
            self.assertEqual(self.client.get(reverse('reports:list')).status_code, 200)
            self.assertEqual(self.client.get(reverse('reports:detail', args=[rep_a.pk])).status_code, 200)

        # Moderator đánh dấu RESOLVED -> ghi reviewed_by, reviewed_at, resolution_note; KHÔNG tự ẩn/xóa tài liệu gốc
        self.client.force_login(self.moderator)
        upd_res = self.client.post(reverse('reports:update', args=[rep_a.pk]), data={
            'status': Report.Status.RESOLVED,
            'resolution_note': 'Đã kiểm tra và ghi nhận xử lý riêng.',
        })
        self.assertRedirects(upd_res, reverse('reports:detail', args=[rep_a.pk]))

        rep_a.refresh_from_db()
        self.assertEqual(rep_a.status, Report.Status.RESOLVED)
        self.assertEqual(rep_a.reviewed_by, self.moderator)
        self.assertIsNotNone(rep_a.reviewed_at)
        self.assertEqual(rep_a.resolution_note, 'Đã kiểm tra và ghi nhận xử lý riêng.')

        # Tài liệu gốc và bình luận gốc vẫn giữ nguyên trạng thái (không tự động ẩn/xóa)
        self.pub_app.refresh_from_db()
        self.assertEqual(self.pub_app.status, Document.Status.APPROVED)
        self.assertEqual(self.pub_app.visibility, Document.Visibility.PUBLIC)
        self.visible_cmt.refresh_from_db()
        self.assertTrue(self.visible_cmt.is_visible)

    def test_cannot_delete_document_or_comment_with_open_reports(self):
        """Không cho phép xóa Document hoặc Comment đang có Report Pending/Reviewing; đóng Report xong mới xóa được."""
        rep_doc = Report.objects.create(reporter=self.user_a, document=self.pub_app, reason=Report.Reason.SPAM)
        rep_cmt = Report.objects.create(reporter=self.user_b, comment=self.visible_cmt, reason=Report.Reason.OTHER)

        # 1. Không xóa được Comment khi có Report Pending -> HTTP 409 & ProtectedError
        self.client.force_login(self.owner)
        res_del_cmt = self.client.post(reverse('comments:delete', args=[self.visible_cmt.pk]))
        self.assertEqual(res_del_cmt.status_code, 409)
        self.assertTrue(Comment.objects.filter(pk=self.visible_cmt.pk).exists())
        with self.assertRaises(ProtectedError):
            self.visible_cmt.delete()

        # 2. Không xóa được Document khi có Report Pending -> HTTP 409 & ProtectedError
        res_del_doc = self.client.post(reverse('documents:delete', args=[self.pub_app.slug]))
        self.assertEqual(res_del_doc.status_code, 409)
        self.assertTrue(Document.objects.filter(pk=self.pub_app.pk).exists())
        self.assertTrue(self.pub_app.file.storage.exists(self.pub_app.file.name))
        with self.assertRaises(ProtectedError):
            self.pub_app.delete()

        # 3. Chuyển sang Reviewing -> vẫn chặn xóa
        rep_doc.status = Report.Status.REVIEWING
        rep_doc.save(update_fields=['status'])
        rep_cmt.status = Report.Status.REVIEWING
        rep_cmt.save(update_fields=['status'])
        self.assertEqual(self.client.post(reverse('documents:delete', args=[self.pub_app.slug])).status_code, 409)
        self.assertEqual(self.client.post(reverse('comments:delete', args=[self.visible_cmt.pk])).status_code, 409)

        # 4. Sau khi đóng Report bình luận (Resolved) -> xóa được Comment
        rep_cmt.status = Report.Status.RESOLVED
        rep_cmt.resolution_note = 'Đã kiểm tra xong.'
        rep_cmt.save(update_fields=['status', 'resolution_note'])
        self.assertRedirects(
            self.client.post(reverse('comments:delete', args=[self.visible_cmt.pk])),
            reverse('documents:detail', args=[self.pub_app.slug])
        )
        self.assertFalse(Comment.objects.filter(pk=self.visible_cmt.pk).exists())

        # 5. Sau khi đóng Report tài liệu (Dismissed) -> xóa được Document
        rep_doc.status = Report.Status.DISMISSED
        rep_doc.resolution_note = 'Báo cáo không có cơ sở.'
        rep_doc.save(update_fields=['status', 'resolution_note'])
        with self.captureOnCommitCallbacks(execute=True):
            res_ok = self.client.post(reverse('documents:delete', args=[self.pub_app.slug]))
        self.assertRedirects(res_ok, reverse('documents:my_list'))
        self.assertFalse(Document.objects.filter(pk=self.pub_app.pk).exists())

    def test_reporter_cannot_process_own_report_conflict_of_interest(self):
        """Moderator, Administrator và Superuser không thể tự xử lý báo cáo do chính mình gửi."""
        rep_mod = Report.objects.create(reporter=self.moderator, document=self.pub_app, reason=Report.Reason.SPAM)
        rep_adm = Report.objects.create(reporter=self.admin_user, comment=self.visible_cmt, reason=Report.Reason.OTHER)
        other_doc = self._make_doc('Tài liệu Khác Cho Superuser', Document.Status.APPROVED, Document.Visibility.PUBLIC)
        rep_sup = Report.objects.create(reporter=self.superuser, document=other_doc, reason=Report.Reason.MISINFORMATION)

        for actor, rep in ((self.moderator, rep_mod), (self.admin_user, rep_adm), (self.superuser, rep_sup)):
            self.client.force_login(actor)
            res = self.client.post(reverse('reports:update', args=[rep.pk]), data={
                'status': Report.Status.RESOLVED,
                'resolution_note': 'Cố tình tự xử lý báo cáo của mình',
            })
            self.assertEqual(res.status_code, 403)
            rep.refresh_from_db()
            self.assertEqual(rep.status, Report.Status.PENDING)
            self.assertIsNone(rep.reviewed_by)

        # Reviewer khác (admin_user) xử lý báo cáo của moderator -> thành công
        self.client.force_login(self.admin_user)
        res_other = self.client.post(reverse('reports:update', args=[rep_mod.pk]), data={
            'status': Report.Status.RESOLVED,
            'resolution_note': 'Quản trị viên khác đã xem xét và xử lý.',
        })
        self.assertRedirects(res_other, reverse('reports:detail', args=[rep_mod.pk]))
        rep_mod.refresh_from_db()
        self.assertEqual(rep_mod.status, Report.Status.RESOLVED)
        self.assertEqual(rep_mod.reviewed_by, self.admin_user)

    def test_report_status_transitions_and_anti_forgery(self):
        """Kiểm tra toàn bộ state machine chuyển trạng thái Report và chống giả mạo."""
        other_doc1 = self._make_doc('Tài liệu Transition 1', Document.Status.APPROVED, Document.Visibility.PUBLIC)
        other_doc2 = self._make_doc('Tài liệu Transition 2', Document.Status.APPROVED, Document.Visibility.PUBLIC)
        other_doc3 = self._make_doc('Tài liệu Transition 3', Document.Status.APPROVED, Document.Visibility.PUBLIC)

        r1 = Report.objects.create(reporter=self.user_a, document=self.pub_app, reason=Report.Reason.SPAM)
        r2 = Report.objects.create(reporter=self.user_a, document=other_doc1, reason=Report.Reason.SPAM)
        r3 = Report.objects.create(reporter=self.user_a, document=other_doc2, reason=Report.Reason.SPAM)
        r4 = Report.objects.create(reporter=self.user_a, document=other_doc3, reason=Report.Reason.SPAM)

        # Người không có permission bị 403
        self.client.force_login(self.user_b)
        self.assertEqual(
            self.client.post(reverse('reports:update', args=[r1.pk]), {'status': Report.Status.REVIEWING}).status_code,
            403
        )

        self.client.force_login(self.moderator)

        # 1. Pending -> Reviewing (thành công, ghi reviewed_by/reviewed_at, bỏ qua giá trị giả mạo)
        res_rev = self.client.post(reverse('reports:update', args=[r1.pk]), data={
            'status': Report.Status.REVIEWING,
            'reviewed_by': self.user_b.pk,
            'reviewed_at': '2000-01-01 00:00:00',
        })
        self.assertRedirects(res_rev, reverse('reports:detail', args=[r1.pk]))
        r1.refresh_from_db()
        self.assertEqual(r1.status, Report.Status.REVIEWING)
        self.assertEqual(r1.reviewed_by, self.moderator)
        self.assertIsNotNone(r1.reviewed_at)

        # 2. Reviewing -> Pending (chuyển ngược bị 400)
        self.assertEqual(
            self.client.post(reverse('reports:update', args=[r1.pk]), {'status': Report.Status.PENDING}).status_code,
            400
        )

        # 3. Reviewing -> Resolved thiếu resolution_note bị 400; đủ note thành công
        self.assertEqual(
            self.client.post(reverse('reports:update', args=[r1.pk]), {'status': Report.Status.RESOLVED, 'resolution_note': 'abc'}).status_code,
            400
        )
        self.assertRedirects(
            self.client.post(reverse('reports:update', args=[r1.pk]), {'status': Report.Status.RESOLVED, 'resolution_note': 'Đã xử lý hoàn tất.'}),
            reverse('reports:detail', args=[r1.pk])
        )
        r1.refresh_from_db()
        self.assertEqual(r1.status, Report.Status.RESOLVED)

        # 4. Resolved là trạng thái kết thúc -> không thể chuyển sang Reviewing/Dismissed/Pending
        for target_st in (Report.Status.REVIEWING, Report.Status.DISMISSED, Report.Status.PENDING):
            self.assertEqual(
                self.client.post(reverse('reports:update', args=[r1.pk]), {'status': target_st, 'resolution_note': 'Thử đổi lại'}).status_code,
                400
            )
            r1.refresh_from_db()
            self.assertEqual(r1.status, Report.Status.RESOLVED)

        # 5. Pending -> Resolved trực tiếp thành công
        self.assertRedirects(
            self.client.post(reverse('reports:update', args=[r2.pk]), {'status': Report.Status.RESOLVED, 'resolution_note': 'Xử lý trực tiếp.'}),
            reverse('reports:detail', args=[r2.pk])
        )
        r2.refresh_from_db()
        self.assertEqual(r2.status, Report.Status.RESOLVED)

        # 6. Pending -> Dismissed trực tiếp thành công, và Dismissed là trạng thái kết thúc
        self.assertRedirects(
            self.client.post(reverse('reports:update', args=[r3.pk]), {'status': Report.Status.DISMISSED, 'resolution_note': 'Không đủ căn cứ.'}),
            reverse('reports:detail', args=[r3.pk])
        )
        r3.refresh_from_db()
        self.assertEqual(r3.status, Report.Status.DISMISSED)
        for target_st in (Report.Status.RESOLVED, Report.Status.REVIEWING, Report.Status.PENDING):
            self.assertEqual(
                self.client.post(reverse('reports:update', args=[r3.pk]), {'status': target_st, 'resolution_note': 'Mở lại'}).status_code,
                400
            )
            r3.refresh_from_db()
            self.assertEqual(r3.status, Report.Status.DISMISSED)

        # 7. Reviewing -> Dismissed thành công
        self.client.post(reverse('reports:update', args=[r4.pk]), {'status': Report.Status.REVIEWING})
        self.assertRedirects(
            self.client.post(reverse('reports:update', args=[r4.pk]), {'status': Report.Status.DISMISSED, 'resolution_note': 'Đã kiểm tra, bỏ qua.'}),
            reverse('reports:detail', args=[r4.pk])
        )
        r4.refresh_from_db()
        self.assertEqual(r4.status, Report.Status.DISMISSED)

    def test_queryset_bulk_delete_and_cascade_delete_protection(self):
        """QuerySet.delete() và cascade deletion bị pre_delete signal chặn khi có Report Pending/Reviewing."""
        # A. Document QuerySet.delete() với Report Pending và Reviewing
        rep_doc = Report.objects.create(reporter=self.user_a, document=self.pub_app, reason=Report.Reason.SPAM)
        with self.assertRaises(ProtectedError), transaction.atomic():
            Document.objects.filter(pk__in=[self.pub_app.pk, self.priv_app.pk]).delete()
        # Rollback toàn bộ transaction: cả pub_app lẫn priv_app đều còn nguyên
        self.assertTrue(Document.objects.filter(pk=self.pub_app.pk).exists())
        self.assertTrue(Document.objects.filter(pk=self.priv_app.pk).exists())
        self.assertTrue(self.pub_app.file.storage.exists(self.pub_app.file.name))

        rep_doc.status = Report.Status.REVIEWING
        rep_doc.save(update_fields=['status'])
        with self.assertRaises(ProtectedError), transaction.atomic():
            Document.objects.filter(pk=self.pub_app.pk).delete()
        self.assertTrue(Document.objects.filter(pk=self.pub_app.pk).exists())

        # Đóng Report tài liệu, nhưng Comment thuộc tài liệu có Report Pending -> Cascade/QuerySet delete vẫn bị chặn
        rep_doc.status = Report.Status.RESOLVED
        rep_doc.resolution_note = 'Đã đóng report tài liệu.'
        rep_doc.save(update_fields=['status', 'resolution_note'])

        rep_cmt = Report.objects.create(reporter=self.user_b, comment=self.visible_cmt, reason=Report.Reason.INAPPROPRIATE_CONTENT)
        with self.assertRaises(ProtectedError), transaction.atomic():
            Document.objects.filter(pk=self.pub_app.pk).delete()
        # Không mất Document, Comment, Report hay file vật lý
        self.assertTrue(Document.objects.filter(pk=self.pub_app.pk).exists())
        self.assertTrue(Comment.objects.filter(pk=self.visible_cmt.pk).exists())
        self.assertTrue(Report.objects.filter(pk=rep_cmt.pk).exists())
        self.assertTrue(self.pub_app.file.storage.exists(self.pub_app.file.name))

        # B. Comment QuerySet.delete() với Report Pending và Reviewing bị chặn
        with self.assertRaises(ProtectedError), transaction.atomic():
            Comment.objects.filter(pk=self.visible_cmt.pk).delete()
        self.assertTrue(Comment.objects.filter(pk=self.visible_cmt.pk).exists())

        rep_cmt.status = Report.Status.REVIEWING
        rep_cmt.save(update_fields=['status'])
        with self.assertRaises(ProtectedError), transaction.atomic():
            Comment.objects.filter(pk=self.visible_cmt.pk).delete()
        self.assertTrue(Comment.objects.filter(pk=self.visible_cmt.pk).exists())

        # Khi Report bình luận đã đóng (Dismissed) -> QuerySet.delete() trên Comment và Document được phép
        rep_cmt.status = Report.Status.DISMISSED
        rep_cmt.resolution_note = 'Không vi phạm.'
        rep_cmt.save(update_fields=['status', 'resolution_note'])
        Comment.objects.filter(pk=self.visible_cmt.pk).delete()
        self.assertFalse(Comment.objects.filter(pk=self.visible_cmt.pk).exists())
        Document.objects.filter(pk=self.pub_app.pk).delete()
        self.assertFalse(Document.objects.filter(pk=self.pub_app.pk).exists())

    def test_django_admin_bulk_delete_blocked_safely_with_open_reports(self):
        """Django Admin bulk delete không bypass pre_delete protection, báo lỗi an toàn và không báo thành công giả."""
        rep_doc = Report.objects.create(reporter=self.user_a, document=self.pub_app, reason=Report.Reason.SPAM)
        rep_cmt = Report.objects.create(reporter=self.user_b, comment=self.visible_cmt, reason=Report.Reason.SPAM)

        self.client.force_login(self.superuser)

        # 1. Bulk delete Document trong Django Admin -> bị chặn an toàn (302 + thông báo lỗi, không xóa)
        doc_admin_url = reverse('admin:documents_document_changelist')
        res_doc = self.client.post(doc_admin_url, data={
            'action': 'delete_selected',
            '_selected_action': [str(self.pub_app.pk), str(self.priv_app.pk)],
            'post': 'yes',
        }, follow=True)
        self.assertEqual(res_doc.status_code, 200)
        self.assertTrue(Document.objects.filter(pk=self.pub_app.pk).exists())
        self.assertTrue(Document.objects.filter(pk=self.priv_app.pk).exists())
        self.assertContains(res_doc, 'Không thể xóa hàng loạt')
        self.assertNotContains(res_doc, 'Successfully deleted')

        # 2. Bulk delete Comment trong Django Admin -> bị chặn an toàn
        cmt_admin_url = reverse('admin:comments_comment_changelist')
        res_cmt = self.client.post(cmt_admin_url, data={
            'action': 'delete_selected',
            '_selected_action': [str(self.visible_cmt.pk)],
            'post': 'yes',
        }, follow=True)
        self.assertEqual(res_cmt.status_code, 200)
        self.assertTrue(Comment.objects.filter(pk=self.visible_cmt.pk).exists())
        self.assertContains(res_cmt, 'Không thể xóa hàng loạt')

        # 3. Khi báo cáo đã đóng -> Superuser vẫn bulk delete bình thường
        rep_cmt.status = Report.Status.RESOLVED
        rep_cmt.resolution_note = 'Đã xử lý xong.'
        rep_cmt.save(update_fields=['status', 'resolution_note'])
        rep_doc.status = Report.Status.DISMISSED
        rep_doc.resolution_note = 'Đã đóng báo cáo.'
        rep_doc.save(update_fields=['status', 'resolution_note'])

        res_ok = self.client.post(doc_admin_url, data={
            'action': 'delete_selected',
            '_selected_action': [str(self.pub_app.pk)],
            'post': 'yes',
        }, follow=True)
        self.assertEqual(res_ok.status_code, 200)
        self.assertFalse(Document.objects.filter(pk=self.pub_app.pk).exists())







