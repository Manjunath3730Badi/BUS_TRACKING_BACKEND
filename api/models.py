

from django.db import models
from django.contrib.auth.hashers import make_password

class Depo(models.Model):
    depo_name = models.CharField(max_length=100, unique=True)
    password = models.CharField(max_length=255)

    def save(self, *args, **kwargs):
        # Hash password only first time
        if not self.pk:
            self.password = make_password(self.password)
        super().save(*args, **kwargs)

    def __str__(self):
        return self.depo_name


class Driver(models.Model):
    bus_id=models.CharField(max_length=120)
    password=models.CharField(max_length=255)

    failed_login_attempts = models.IntegerField(default=0)
    locked_until = models.DateTimeField(null=True, blank=True)

    def __str__(self):
        return self.bus_id


class Admin(models.Model):
    name=models.CharField(max_length=20)
    password=models.CharField(max_length=10)

    def __str__(self):
        return self.name

class Add_bus(models.Model):
    bus_id=models.CharField(max_length=20)
    starting_from=models.CharField(max_length=50)
    stop_to=models.CharField(max_length=50)
    via_to=models.CharField(max_length=100)
    depature_time=models.TimeField()
    depo = models.CharField(max_length=100)



class DriverLiveLocation(models.Model):
    driver = models.ForeignKey(Driver, on_delete=models.CASCADE)
    bus_id=models.CharField(max_length=500)
    depo=models.CharField(max_length=50)
    starting_from=models.CharField(max_length=500)
    stop_to=models.CharField(max_length=500)
    via_to=models.CharField(max_length=500)
    depature_time=models.TimeField()
    latitude=models.FloatField()
    longitude=models.FloatField()
    updated_at=models.DateTimeField(auto_now=True)




class BusStop(models.Model):
    bus_id=models.CharField(max_length=20)
    stop_name = models.CharField(max_length=250, unique=False)
    latitude = models.FloatField()
    longitude = models.FloatField()
    sequence_no = models.IntegerField()

    def __str__(self):
        return self.stop_name


class VisitedStop(models.Model):
    bus_id = models.CharField(max_length=20)
    stop_name = models.CharField(max_length=100)
    trip_date = models.DateField(auto_now_add=True)
    visited_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ('bus_id', 'stop_name', 'trip_date')


class TripException(models.Model):
    depo = models.CharField(max_length=100)
    bus_id = models.CharField(max_length=20)

    assigned_route = models.TextField()

    completed_route = models.TextField()

    remaining_route = models.TextField()

    trip_date = models.DateField(auto_now_add=True)

    created_at = models.DateTimeField(auto_now_add=True)
