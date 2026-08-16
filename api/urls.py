
from django.urls import path
from nltk.corpus import names

from . import views
from django.conf import settings
from django.conf.urls.static import static
from .views import driver_login_api, update_location_api, driver_logout_api, get_bus_trips, home_api, \
    track_location_api, search_bus_api

urlpatterns = [
    path('', views.home,name='home'),
    path('track_location/',views.track_location,name='track_location'),
    path('driver_login/',views.driver_login,name='driver_login'),
    path('admin_login/',views.admin_login,name='admin_login'),
    path('add_bus/',views.add_bus,name='add_bus'),
    path('view_bus/',views.view_bus,name='view_bus'),
    path('delete_bus/<str:id>/',views.delete_bus,name='delete_bus'),
    path('update_bus/<str:id>/',views.update_bus,name='update_bus'),
    path('admin_work/',views.admin_work,name='admin_work'),
    path('update_location/',views.update_location,name='update_location'),
    path('driver_logout/',views.driver_logout,name='driver_logout'),
    path('search_bus/',views.search_bus,name='search_bus'),
    path('create_driver/',views.create_driver,name='create_driver'),
    path('create_depo/', views.create_depo, name='create_depo'),


    path('depo_login/', views.depo_login, name='depo_login'),
    path('depo_dashboard/', views.depo_dashboard, name='depo_dashboard'),
    path('depo_logout/', views.depo_logout, name='depo_logout'),
    path('show_depo_bus/',views.show_depo_bus,name='show_depo_bus'),


    path('reset_depo_password/',views.reset_depo_password,name='reset_depo_password'),
    path('admin_logout/',views.admin_logout,name='admin_logout'),
    path('reset_driver_password/',views.reset_driver_password,name='reset_driver_password'),
    path('add_stop/',views.add_stop,name='add_stop'),
    path('trip_errors/',views.trip_errors,name='trip_errors'),
    path('privacy_policy/', views.privacy_policy,name='privacy_policy'),
    path('terms/', views.terms, name='terms'),
    path('about/',views.about,name='about'),
    path('get_live_location/<str:trip_id>/',views.get_live_location,name="get_live_location"),
    path("city_management/",views.city_management,name="city_management"),
    path("add_city/",views.add_city,name="add_city"),
    path("update_city/<int:city_id>/",views.update_city,name="update_city"),
    path("delete_city/<int:city_id>/",views.delete_city,name="delete_city"),
    path("manage_stops/", views.manage_stops, name="manage_stops"),
    path("update_stop/<int:stop_id>/", views.update_stop, name="update_stop"),
    path("delete_stop/<int:stop_id>/", views.delete_stop, name="delete_stop"),
    path("bus-stops/update/<int:stop_id>/",views.update_bus_stop,name="update_bus_stop"),
    path("bus-stops/delete/<int:stop_id>/",views.delete_bus_stop,name="delete_bus_stop"),
    path("bus-stops/",views.bus_stop_list,name="bus_stop_list"),




    path('api/driver-login/', driver_login_api),
    path('api/update-location/', update_location_api),
    path('api/driver-logout/', driver_logout_api),
    path('api/get_bus_trips/<str:bus_id>/', get_bus_trips),
    path('api/home_api', home_api),
    path('api/track-location/', track_location_api),
    path('api/search-bus/', search_bus_api),
    path('api/all-locations/', views.all_locations),
    path('api/check-active-trip/', views.check_active_trip),
    path('api/end_trip_api/', views.end_trip_api),
    path('assign-bus/<int:bus_id>/', views.assign_bus,name='assign_bus'),
    path('complete-bus/<int:bus_id>/', views.complete_bus,name='complete_bus'),




]


urlpatterns += static(
    settings.STATIC_URL,
    document_root=settings.STATICFILES_DIRS[0]
)