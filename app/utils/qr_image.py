"""QR code PNG image rendering using qrcode[pil]."""

import io

import qrcode

from qrcode.constants import ERROR_CORRECT_M

def render_khqr_png(qr_string: str, *, box_size: int = 10, border: int = 4) -> bytes:

    """Render a KHQR string into PNG bytes suitable for bank app scanning."""

    qr = qrcode.QRCode(

        version=None,

        error_correction=ERROR_CORRECT_M,

        box_size=box_size,

        border=border,

    )

    qr.add_data(qr_string)

    qr.make(fit=True)

    image = qr.make_image(fill_color="#111827", back_color="#FFFFFF")

    buffer = io.BytesIO()

    image.save(buffer, format="PNG")

    return buffer.getvalue()
