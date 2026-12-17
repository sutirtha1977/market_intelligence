# operations/home_dashboard/home_ops/home_styles.py
#
# Home styling now lives in core/widgets.py (style_home), with colors from
# core/styles.py. This shim keeps existing imports (e.g. in srt_ops.py) working.

from core.widgets import style_home


def inject_home_styles():
    style_home()