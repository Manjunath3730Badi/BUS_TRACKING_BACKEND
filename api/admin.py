from django.contrib import admin
from .models import Driver, DriverLiveLocation, Add_bus

admin.site.register(Add_bus)
admin.site.register(DriverLiveLocation)

# Register your models here.
