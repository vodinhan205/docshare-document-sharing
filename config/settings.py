import os
from pathlib import Path
from dotenv import load_dotenv
from django.core.exceptions import ImproperlyConfigured

# Build paths inside the project like this: BASE_DIR / 'subdir'.
BASE_DIR = Path(__file__).resolve().parent.parent

# Tải biến môi trường từ tệp .env ở thư mục gốc workspace
load_dotenv(BASE_DIR / '.env')

# SECRET_KEY bắt buộc phải có trong biến môi trường, không dùng giá trị mặc định cố định
SECRET_KEY = os.getenv('SECRET_KEY')
if not SECRET_KEY:
    raise ImproperlyConfigured(
        "Biến môi trường SECRET_KEY không được để trống. "
        "Vui lòng thiết lập SECRET_KEY trong tệp .env."
    )

# DEBUG chỉ được bật trong môi trường phát triển (mặc định False nếu không cấu hình)
DEBUG = os.getenv('DEBUG', 'False').lower() in ('true', '1', 'yes')

ALLOWED_HOSTS = [h.strip() for h in os.getenv('ALLOWED_HOSTS', 'localhost,127.0.0.1').split(',') if h.strip()]

# Application definition
INSTALLED_APPS = [
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',
    
    # Custom apps của dự án
    'accounts.apps.AccountsConfig',
    'categories.apps.CategoriesConfig',
    'documents.apps.DocumentsConfig',
    'comments.apps.CommentsConfig',
    'dashboard.apps.DashboardConfig',
    'notifications.apps.NotificationsConfig',
]

# Custom User Model - Bắt buộc khai báo trước lần migration đầu tiên
AUTH_USER_MODEL = 'accounts.CustomUser'

MIDDLEWARE = [
    'django.middleware.security.SecurityMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
]

ROOT_URLCONF = 'config.urls'

TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [BASE_DIR / 'templates'],
        'APP_DIRS': True,
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.debug',
                'django.template.context_processors.request',
                'django.contrib.auth.context_processors.auth',
                'django.contrib.messages.context_processors.messages',
                'notifications.context_processors.unread_notifications_count',
            ],
        },
    },
]

WSGI_APPLICATION = 'config.wsgi.application'

# Database Configuration - Sử dụng MySQL 8.4 Server và mysqlclient
# Kiểm tra chặt chẽ các biến môi trường bắt buộc, không dùng DB_PASSWORD rỗng mặc định
DB_NAME = os.getenv('DB_NAME')
DB_USER = os.getenv('DB_USER')
DB_PASSWORD = os.getenv('DB_PASSWORD')
DB_HOST = os.getenv('DB_HOST', 'localhost')
DB_PORT = os.getenv('DB_PORT', '3306')

missing_db_vars = []
if not DB_NAME:
    missing_db_vars.append('DB_NAME')
if not DB_USER:
    missing_db_vars.append('DB_USER')
if DB_PASSWORD is None or DB_PASSWORD == '':
    missing_db_vars.append('DB_PASSWORD')
if not DB_HOST:
    missing_db_vars.append('DB_HOST')
if not DB_PORT:
    missing_db_vars.append('DB_PORT')

if missing_db_vars:
    raise ImproperlyConfigured(
        f"Thiếu các biến cấu hình cơ sở dữ liệu bắt buộc trong .env: {', '.join(missing_db_vars)}. "
        "Vui lòng thiết lập đầy đủ trong tệp .env trước khi khởi chạy ứng dụng."
    )

DATABASES = {
    'default': {
        'ENGINE': 'django.db.backends.mysql',
        'NAME': DB_NAME,
        'USER': DB_USER,
        'PASSWORD': DB_PASSWORD,
        'HOST': DB_HOST,
        'PORT': DB_PORT,
        'OPTIONS': {
            'charset': 'utf8mb4',
            'init_command': "SET sql_mode='STRICT_TRANS_TABLES'",
        },
    }
}

# Password validation
AUTH_PASSWORD_VALIDATORS = [
    {
        'NAME': 'django.contrib.auth.password_validation.UserAttributeSimilarityValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator',
        'OPTIONS': {'min_length': 8},
    },
    {
        'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator',
    },
]

# Internationalization
LANGUAGE_CODE = 'vi'
TIME_ZONE = 'Asia/Ho_Chi_Minh'
USE_I18N = True
USE_TZ = True

# Static files (CSS, JavaScript, Images)
STATIC_URL = '/static/'
STATICFILES_DIRS = [BASE_DIR / 'static']
STATIC_ROOT = BASE_DIR / 'staticfiles'

# Media files
# 1. Public Media Storage: Lưu trữ các tệp công khai (ảnh đại diện người dùng avatar)
# Có thể truy cập công khai qua MEDIA_URL trong môi trường phát triển.
MEDIA_URL = '/media/'
MEDIA_ROOT = BASE_DIR / 'media'

# 2. Private Media Storage: Lưu trữ an toàn các tệp tài liệu riêng tư (Phase 4+)
# Tuyệt đối KHÔNG cấu hình public URL route cho PRIVATE_MEDIA_ROOT.
# Mọi thao tác tải xuống/truy cập tài liệu bắt buộc phải qua Django view có kiểm tra quyền server-side.
PRIVATE_MEDIA_ROOT = BASE_DIR / 'private_media'

# Default primary key field type
DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'

# URL chuyển hướng xác thực người dùng
LOGIN_URL = 'accounts:login'
LOGIN_REDIRECT_URL = 'home'
LOGOUT_REDIRECT_URL = 'home'

# Dung lượng tải lên tối đa: 25MB
MAX_UPLOAD_SIZE = 25 * 1024 * 1024
