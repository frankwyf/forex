from django.contrib import admin
from .models import CollectionResult, CollectionRun, HistoricalData, RecentData, RecentSnapshot

# Register your models here.
admin.site.register(HistoricalData)
admin.site.register(RecentData)


class ReadOnlyCollectionAdmin(admin.ModelAdmin):
    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


admin.site.register(CollectionRun, ReadOnlyCollectionAdmin)
admin.site.register(CollectionResult, ReadOnlyCollectionAdmin)
admin.site.register(RecentSnapshot, ReadOnlyCollectionAdmin)
