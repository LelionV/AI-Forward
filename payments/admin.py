from django.contrib import admin

from .models import MpesaConfig, MpesaTransaction


@admin.register(MpesaConfig)
class MpesaConfigAdmin(admin.ModelAdmin):
    """Kept read-only here: edit M-PESA settings in the management portal, which validates them."""

    exclude = ("consumer_secret", "callback_token")

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    def has_change_permission(self, request, obj=None):
        return False


@admin.register(MpesaTransaction)
class MpesaTransactionAdmin(admin.ModelAdmin):
    list_display = ("trans_id", "amount", "bill_ref_number", "payer_name", "status", "enrollment", "received_at")
    list_filter = ("status", "transaction_type")
    search_fields = ("trans_id", "bill_ref_number", "payer_name", "msisdn")
    readonly_fields = [f.name for f in MpesaTransaction._meta.fields if f.name not in ("status", "note", "enrollment")]
    raw_id_fields = ("enrollment",)
