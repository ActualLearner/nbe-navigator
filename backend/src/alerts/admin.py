from django.contrib import admin

from .models import AlertDelivery, AlertEvent, AlertSubscription

admin.site.register(AlertSubscription)
admin.site.register(AlertEvent)
admin.site.register(AlertDelivery)
