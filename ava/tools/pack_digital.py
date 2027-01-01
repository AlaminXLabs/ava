"""25 computer, network, photo and print numbers."""
from math import ceil, hypot, log2

from ..formulas import formulas

formulas(globals(), "pack_digital", "Computer, network, photo and print",
         "file size|internet|server|photo|print|কম্পিউটার|ইন্টারনেট|ছবির|প্রিন্ট|স্টোরেজ", {
    "upload_minutes": lambda mb=100, upload_mbps=2: mb * 8 / upload_mbps / 60,
    "speed_from_download": lambda mb=100, seconds=80: mb * 8 / seconds,
    "month_data_gb": lambda mb_per_day=500: mb_per_day * 30 / 1024,
    "audio_size_mb": lambda kbps=128, minutes=4: kbps * minutes * 60 / 8 / 1000,
    "raw_image_mb": lambda width=1920, height=1080, bits=24: width * height * bits / 8 / 1e6,
    "megapixels": lambda width=4000, height=3000: width * height / 1e6,
    "print_width_inch": lambda pixels=3000, dpi=300: pixels / dpi,
    "pixels_for_print": lambda inch=8, dpi=300: inch * dpi,
    "resize_height": lambda width=1920, height=1080, new_width=640: height * new_width / width,
    "screen_width_inch": lambda diagonal=6.5, width_ratio=9, height_ratio=20: diagonal * width_ratio / hypot(width_ratio, height_ratio),
    "video_frames": lambda fps=30, seconds=60: fps * seconds,
    "timelapse_shots": lambda video_seconds=10, fps=30: video_seconds * fps,
    "shot_interval": lambda event_minutes=60, video_seconds=10, fps=30: event_minutes * 60 / (video_seconds * fps),
    "field_crop_focal": lambda focal_mm=50, crop=1.5: focal_mm * crop,
    "print_pages_cost": lambda pages=100, per_page=2.5, binding=50: pages * per_page + binding,
    "sheets_needed": lambda pages=45, pages_per_sheet=2: ceil(pages / pages_per_sheet),
    "paper_weight_g": lambda sheets=500, gsm=70: sheets * gsm * 0.06237,
    "cards_per_sheet": lambda sheet_w=210, sheet_h=297, card_w=90, card_h=55: (sheet_w // card_w) * (sheet_h // card_h),
    "bits_needed": lambda values=1000: ceil(log2(values)),
    "host_count": lambda prefix=24: 2 ** (32 - int(prefix)) - 2 if 0 <= prefix <= 30 else 0,
    "uptime_minutes_down": lambda uptime_percent=99.9, days=30: (100 - uptime_percent) / 100 * days * 1440,
    "requests_per_second": lambda requests_per_day=864000: requests_per_day / 86400,
    "backup_copies_gb": lambda data_gb=10, copies=7: data_gb * copies,
    "battery_screen_hours": lambda battery_mah=5000, drain_ma=400: battery_mah / drain_ma,
    "typing_minutes": lambda words=1200, wpm=40: words / wpm,
})
