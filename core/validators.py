"""Shared file upload and security validators."""

import os
from django.core.exceptions import ValidationError

ALLOWED_DOCUMENT_EXTENSIONS = {
    '.pdf', '.txt', '.md', '.doc', '.docx', '.ppt', '.pptx',
    '.xls', '.xlsx', '.csv', '.zip', '.py', '.ipynb',
}
ALLOWED_IMAGE_EXTENSIONS = {'.png', '.jpg', '.jpeg', '.webp', '.gif'}
MAX_UPLOAD_SIZE_BYTES = 10 * 1024 * 1024  # 10 MB


def validate_document_file(value):
    """Validate uploaded document extension and maximum size."""
    ext = os.path.splitext(value.name)[1].lower()
    if ext not in ALLOWED_DOCUMENT_EXTENSIONS and ext not in ALLOWED_IMAGE_EXTENSIONS:
        allowed = ', '.join(sorted(ALLOWED_DOCUMENT_EXTENSIONS | ALLOWED_IMAGE_EXTENSIONS))
        raise ValidationError(f'Unsupported file type "{ext}". Allowed types: {allowed}')
    if value.size > MAX_UPLOAD_SIZE_BYTES:
        raise ValidationError('File size must not exceed 10 MB.')


def validate_image_file(value):
    """Validate uploaded image extension and maximum size."""
    ext = os.path.splitext(value.name)[1].lower()
    if ext not in ALLOWED_IMAGE_EXTENSIONS:
        raise ValidationError('Only PNG, JPG, JPEG, WEBP, and GIF images are allowed.')
    if value.size > 5 * 1024 * 1024:
        raise ValidationError('Image size must not exceed 5 MB.')
