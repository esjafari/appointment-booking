"""Persian user-facing message constants for the API."""

REGISTER_SUCCESS = "ثبت‌نام با موفقیت انجام شد."
EMAIL_ALREADY_EXISTS = "ایمیل قبلا ثبت شده است."
INVALID_CREDENTIALS = "ایمیل یا رمز عبور نادرست است."
LOGOUT_SUCCESS = "خروج با موفقیت انجام شد."
INVALID_REFRESH_TOKEN = "توکن تازه‌سازی نامعتبر است."
PROFILE_UPDATED = "پروفایل با موفقیت به‌روزرسانی شد."
PASSWORD_CHANGED = "رمز عبور با موفقیت تغییر یافت."
INVALID_CURRENT_PASSWORD = "رمز عبور فعلی نادرست است."
PERMISSION_DENIED = "دسترسی غیرمجاز است."
USER_NOT_FOUND = "کاربر پیدا نشد."
ROLE_UPDATED = "نقش کاربر با موفقیت به‌روزرسانی شد."
THROTTLED = "تعداد درخواست‌ها بیش از حد مجاز است."
VALIDATION_ERROR = "خطای اعتبارسنجی."
BUSINESS_NOT_FOUND = "کسب‌وکار پیدا نشد."
SERVICE_NOT_FOUND = "خدمت پیدا نشد."
CATEGORY_NOT_FOUND = "دسته‌بندی پیدا نشد."
INVALID_JALALI_DATE = "تاریخ شمسی نامعتبر است."
INVALID_TIME_RANGE = "بازه زمانی نامعتبر است."
WORKING_HOURS_OVERLAP = "بازه‌های ساعات کاری هم‌پوشانی دارند."
DAY_OFF_NOT_FOUND = "روز تعطیل پیدا نشد."
BLOCKED_TIME_NOT_FOUND = "بازه مسدود پیدا نشد."
APPOINTMENT_NOT_FOUND = "نوبت پیدا نشد."
SLOT_BEING_BOOKED = "این زمان در حال رزرو است."
APPOINTMENT_SLOT_NOT_AVAILABLE = "زمان انتخاب‌شده قابل رزرو نیست."
APPOINTMENT_START_IN_PAST = "زمان شروع باید در آینده باشد."
INVALID_APPOINTMENT_TRANSITION = "انتقال وضعیت نوبت نامعتبر است."
PAYMENT_DEADLINE_EXPIRED = "مهلت پرداخت تمام شده است."
APPOINTMENT_NOT_PENDING = "نوبت در وضعیت در انتظار پرداخت نیست."
APPOINTMENT_NOT_CONFIRMED = "نوبت تایید نشده است."
CANNOT_CANCEL_APPOINTMENT = "امکان لغو این نوبت وجود ندارد."
DAY_OFF_ALREADY_EXISTS = "این تاریخ قبلا به‌عنوان تعطیل ثبت شده است."
PAYMENT_DEADLINE_CANCELLED_REASON = "مهلت پرداخت تمام شد"

APPOINTMENT_STATUS_LABELS = {
    "PENDING": "در انتظار پرداخت",
    "CONFIRMED": "تاییدشده",
    "REJECTED": "ردشده",
    "CANCELLED": "لغوشده",
    "COMPLETED": "انجام‌شده",
    "NO_SHOW": "عدم حضور",
}

BOOKING_EMAIL_SUBJECT = "تایید رزرو نوبت"
BOOKING_EMAIL_BODY = (
    "{full_name} عزیز،\n\n"
    "نوبت شما با موفقیت ثبت شد.\n"
    "خدمت: {service_name}\n"
    "کسب‌وکار: {business_name}\n"
    "زمان: {start_time_jalali}\n"
    "مبلغ: {price} تومان\n"
    "شناسه نوبت: {appointment_id}\n\n"
    "لطفا مبلغ نوبت را تا پایان مهلت پرداخت (۱۵ دقیقه پس از ثبت نوبت) "
    "پرداخت کنید؛ در غیر این صورت نوبت به طور خودکار لغو می‌شود."
)

STATUS_EMAIL_SUBJECT = "تغییر وضعیت نوبت"
STATUS_EMAIL_REASON_LINE = "دلیل: {reason}\n"
STATUS_EMAIL_BODY = (
    "{full_name} عزیز،\n\n"
    "وضعیت نوبت شما تغییر کرد.\n"
    "خدمت: {service_name}\n"
    "کسب‌وکار: {business_name}\n"
    "زمان: {start_time_jalali}\n"
    "وضعیت جدید: {status_label}\n"
    "{reason_line}"
)

REMINDER_EMAIL_SUBJECT = "یادآوری نوبت"
REMINDER_EMAIL_BODY = (
    "{full_name} عزیز،\n\n"
    "یادآوری: نوبت شما به زودی برگزار می‌شود.\n"
    "خدمت: {service_name}\n"
    "کسب‌وکار: {business_name}\n"
    "زمان: {start_time_jalali}\n"
)

SCHEMA_TITLE = "سامانه رزرو نوبت آنلاین"
SCHEMA_DESCRIPTION = "مستندات API سامانه رزرو نوبت کلینیک یا سالن."

AUTH_SUMMARY = "احراز هویت"
AUTH_DESCRIPTION = "ثبت‌نام، ورود، تمدید توکن، خروج و مدیریت پروفایل."
BUSINESS_SUMMARY = "کسب‌وکار"
BUSINESS_DESCRIPTION = "مدیریت کسب‌وکارها و دسته‌بندی‌ها."
SERVICE_SUMMARY = "خدمت"
SERVICE_DESCRIPTION = "مدیریت خدمات کسب‌وکارها."
SCHEDULING_SUMMARY = "زمان‌بندی"
SCHEDULING_DESCRIPTION = "مدیریت ساعات کاری، تعطیلات و بازه‌های مسدود."
AVAILABILITY_SUMMARY = "زمان‌های آزاد"
AVAILABILITY_DESCRIPTION = "مشاهده زمان‌های قابل رزرو."
APPOINTMENT_SUMMARY = "نوبت"
APPOINTMENT_DESCRIPTION = "رزرو و مدیریت نوبت‌ها."
ADMIN_SUMMARY = "مدیریت"
ADMIN_DESCRIPTION = "APIهای مدیریتی ادمین."

APPOINTMENT_BOOKING_REQUEST_EXAMPLE = "نمونه درخواست رزرو نوبت"
APPOINTMENT_BOOKING_RESPONSE_EXAMPLE = "نمونه پاسخ رزرو نوبت"