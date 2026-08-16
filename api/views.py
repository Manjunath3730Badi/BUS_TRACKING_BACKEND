from email.policy import default
from turtledemo.penrose import start

from django.conf import settings
from django.db import router
from django.db.models.expressions import result
from django.http import JsonResponse
from django_ratelimit.decorators import ratelimit
from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.response import Response
from django.contrib.auth import authenticate,login,logout
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.contrib.auth.hashers import check_password,make_password
from django.shortcuts import render,redirect
from django.http import HttpResponse
from functools import wraps
from django.contrib.admin.views.decorators import staff_member_required
from django.http import HttpResponseForbidden
from django.shortcuts import get_object_or_404
import jwt
from datetime import date , datetime
from django.utils import timezone
from datetime import timedelta
from channels.layers import get_channel_layer
from asgiref.sync import async_to_sync
from django.urls import reverse
from .models import Depo, Driver,Add_bus,DriverLiveLocation,BusAssignment,City




#  REAL LOGIN START FROM HERE


# =================================================================


#              USER CODE OR PUBLIC USER CODE


# ==================================================================



import logging

logger = logging.getLogger(__name__)





def home(request):
    return render(request,'home.html')





#  USING FEATURE FLAGS CODE

def track_location(request):
    if not settings.FEATURES["track_location"]:
        return HttpResponse("you can't search bus location temporarily disabled")


    result = []

    if request.method == 'POST':
        user_start = request.POST.get('starting_from').strip().lower()
        user_stop = request.POST.get('stop_to').strip().lower()

        # check live buses
        live_buses = DriverLiveLocation.objects.all()

        for bus in live_buses:
            route = [bus.starting_from.strip().lower()]

            if bus.via_to:
                route.extend([place.strip().lower() for place in bus.via_to.split(',')])

            route.append(bus.stop_to.strip().lower())

            if user_start in route and user_stop in route:
                if route.index(user_start) < route.index(user_stop):
                    result.append(bus)

        # check permanent buses also
        buses = Add_bus.objects.all()

        for bus in buses:
            route = [bus.starting_from.strip().lower()]

            if bus.via_to:
                route.extend([place.strip().lower() for place in bus.via_to.split(',')])

            route.append(bus.stop_to.strip().lower())

            if user_start in route and user_stop in route:
                if route.index(user_start) < route.index(user_stop):

                    # avoid duplicate bus ids
                    already_exists = False
                    for existing_bus in result:
                        if existing_bus.bus_id == bus.bus_id:
                            already_exists = True
                            break

                    if not already_exists:
                        result.append(bus)

        # sort by departure time
        result = sorted(result, key=lambda bus: bus.depature_time)

        if result:
            return render(request, 'search_bus.html', {'result': result})

        return render(request, 'track_location.html', {
            'error': 'Bus not found'
        })

    return render(request, 'track_location.html')







#  USING FEATURE FLAGS CODE

def search_bus(request):
    if not settings.FEATURES["search_bus"]:
        return HttpResponse("Add bus temporarily disabled")


    result = None

    if request.method == 'POST':
        starting_from = request.POST.get('starting_from')
        stop_to = request.POST.get('stop_to')


        # search bus from permanent database
        bus =Add_bus.objects.filter(
            starting_from__iexact=starting_from.strip(),
            stop_to__iexact=stop_to.strip(),
        )

        if bus:
            # check if driver live location exists
            live =DriverLiveLocation.objects.filter(
                bus_id=bus.bus_id
            )

            if live:
                # copy bus details into live object
                live.starting_from = bus.starting_from
                live.stop_to = bus.stop_to
                live.via_to = bus.via_to
                live.depature_time = bus.depature_time
                live.arrival_time = bus.arrival_time
                result = live
            else:
                # if no live location, show normal bus data
                result = bus

    return render(request, 'search_bus.html', {'result': result},
                  {"google_map_api_key":settings.GOOGLE_MAP_API_KEY})





# ************************************************************************


#    USER CODE WORK END HERE


# ************************************************************************




# =========================================================================


#               DRIVER CODE START FROM HERE


# ==========================================================================



#  USING FEATURE FLAGS CODE
@ratelimit(key='ip', rate='5/m', block=True)
def driver_login(request):

    if not settings.FEATURES["driver_login"]:
        return HttpResponse("driver login temporarily disabled")


    if request.method == 'POST':
        bus_id = request.POST.get('bus_id')
        password = request.POST.get('password')

        driver =Driver.objects.filter(bus_id=bus_id).first()

        if driver and check_password(password,driver.password):
            logger.info(
                f"Driver login successful: {driver.bus_id}"
            )


            return redirect('update_location')

        else:
            messages.error(
                request,
                'Invalid bus_id or password. Please enter correct details.'
            )
            return render(request, 'driver_login.html')

    return render(request, 'driver_login.html')






def driver_login_required(view_func):
    @wraps(view_func)
    def wrapper(request, *args, **kwargs):

        if 'driver_id' not in request.session:
            return redirect('driver_login')

        if 'bus_id' not in request.session:
            return redirect('driver_login')

        return view_func(request, *args, **kwargs)

    return wrapper





#  USING FEATURE FLAGS CODE
@driver_login_required
def update_location(request):

    if not settings.FEATURES["update_location"]:
        return HttpResponse("Add bus temporarily disabled")


    if 'bus_id' not in request.session:
        return redirect('driver_login')

    bus_id = request.session['bus_id']



    if request.method == 'POST':
        entered_bus_id = request.POST.get('bus_id')
        starting_from =request.POST.get('starting_from')
        stop_to =request.POST.get('stop_to')
        via_to =request.POST.get('via_to')
        depature_time =request.POST.get('depature_time')
        latitude =request.POST.get('latitude')
        longitude =request.POST.get('longitude')


        # compare entered bus with logged-in bus
        if entered_bus_id != bus_id:
            return render(request, 'update_location.html', {
                'error': 'Invalid bus id'
            })


        # validation
        if not starting_from or not stop_to or not via_to or not depature_time:
            return render(request, 'update_location.html', {
                'error': 'Please enter all fields'
            })

        if not latitude or not longitude:
            return render(request, 'update_location.html', {
                'error': 'Please allow location access'
            })


        # check permanent bus data
        bus_data =Add_bus.objects.filter(bus_id=bus_id,
                                      starting_from=starting_from,
                                      stop_to=stop_to,
                                      via_to=via_to,
                                      depature_time=depature_time).first()

        if not bus_data:
            return render(request, 'update_location.html', {
                'error': 'Bus not found'
            })


        # compare entered data with database data
        if (
                str(bus_data.bus_id).strip() != str(bus_id).strip() or
                bus_data.starting_from.strip().lower() != starting_from.strip().lower() or
                bus_data.stop_to.strip().lower() != stop_to.strip().lower() or
                bus_data.via_to.strip().lower() != via_to.strip().lower() or
                str(bus_data.depature_time)[:5] != depature_time
        ):
            return render(request, 'update_location.html', {
                    'error': 'Please enter valid data'
                })

        # get logged in driver
        driver =Driver.objects.get(bus_id=bus_id)


        # delete only logged-in driver's old location
        DriverLiveLocation.objects.filter(bus_id=bus_id).delete()

        # create new live location
        DriverLiveLocation.objects.create(
            driver=driver,
            bus_id=bus_id,
            starting_from=starting_from,
            stop_to=stop_to,
            via_to=via_to,
            depature_time=depature_time,
            latitude=float(latitude),
            longitude=float(longitude)
        )

        return redirect('driver_logout')


    return render(request, 'update_location.html')





@driver_login_required

#  USING FEATURE FLAGS CODE

def driver_logout(request):
    if not settings.FEATURES["driver_logout"]:
        return HttpResponse("driver logout temporarily disabled")


    if request.method == 'POST':
        if 'bus_id' in request.session:
            bus_id = request.session['bus_id']

            DriverLiveLocation.objects.filter(bus_id=bus_id).delete()

            del request.session['bus_id']
        return redirect('driver_login')

    return render(request, 'driver_logout.html')




# ***************************************************************************


#          DRIVER USES CODE END HERE


# ***************************************************************************



# ============================================================================


#                   ADMIN WORK CODE START FROM HERE


# ============================================================================
logger = logging.getLogger(__name__)


@ratelimit(key='ip', rate='5/m', block=True)
def admin_login(request):

    if request.user.is_authenticated:

        if request.user.is_superuser:
            return redirect('admin_work')

        return redirect('home')

    if request.method == 'POST':

        username = request.POST.get('name', '').strip()
        password = request.POST.get('password', '')

        if not username or not password:

            return render(
                request,
                'admin_login.html',
                {
                    'error': 'Invalid username or password'
                }
            )

        user = authenticate(
            request,
            username=username,
            password=password
        )

        if user is not None and user.is_superuser:

            login(request, user)

            # Optional: identify this session as admin
            request.session['role'] = 'admin'

            logger.info(
                "Admin login successful: %s",
                user.username
            )

            return redirect('admin_work')

        logger.warning(
            "Failed admin login attempt for username: %s",
            username
        )

        return render(
            request,
            'admin_login.html',
            {
                'error': 'Invalid username or password'
            }
        )

    return render(request, 'admin_login.html')



def admin_required(view_func):

    @wraps(view_func)
    def wrapper(request, *args, **kwargs):

        if not request.user.is_authenticated:
            return redirect('admin_login')

        if not request.user.is_superuser:
            return HttpResponseForbidden(
                "Admin access required."
            )

        return view_func(request, *args, **kwargs)

    return wrapper




@admin_required
@staff_member_required
@login_required
def admin_work(request):


    if not request.user.is_superuser:
        return HttpResponseForbidden(
            "You are not allowed to access this page"
        )

    return render(request, 'admin_work.html')




@admin_required
@staff_member_required
@login_required
def city_management(request):

    if not request.user.is_superuser:
        return HttpResponseForbidden(
            "You are not allowed to access this page"
        )

    cities = City.objects.all().order_by("name")

    return render(
        request,
        "city_management.html",
        {
            "cities": cities
        }
    )





@staff_member_required
@login_required
def add_city(request):

    if not request.user.is_superuser:
        return HttpResponseForbidden(
            "You are not allowed to access this page"
        )

    if request.method == "POST":

        city_name = request.POST.get("name", "").strip()

        if not city_name:
            messages.error(request, "City name is required.")
            return redirect("city_management")

        # Check case-insensitively
        if City.objects.filter(name__iexact=city_name).exists():
            messages.error(request, "City already exists.")
            return redirect("city_management")

        City.objects.create(
            name=city_name,
            is_active=True
        )

        messages.success(request, "City added successfully.")

        return redirect("city_management")

    return redirect("city_management")





@staff_member_required
@login_required
def update_city(request, city_id):

    if not request.user.is_superuser:
        return HttpResponseForbidden(
            "You are not allowed to access this page"
        )

    city = get_object_or_404(City, id=city_id)

    if request.method == "POST":

        city_name = request.POST.get("name", "").strip()

        if not city_name:
            messages.error(request, "City name is required.")
            return redirect("city_management")

        # Don't allow duplicate city names
        duplicate = City.objects.filter(
            name__iexact=city_name
        ).exclude(id=city.id).exists()

        if duplicate:
            messages.error(request, "Another city with this name already exists.")
            return redirect("city_management")

        city.name = city_name
        city.save()

        messages.success(request, "City updated successfully.")

    return redirect("city_management")





@staff_member_required
@login_required
def delete_city(request, city_id):

    if not request.user.is_superuser:
        return HttpResponseForbidden(
            "You are not allowed to access this page"
        )

    city = get_object_or_404(City, id=city_id)

    if request.method == "POST":

        city.delete()

        messages.success(request, "City deleted successfully.")

    return redirect("city_management")






@staff_member_required
@login_required

def create_driver(request):


    if not request.user.is_superuser:
        return HttpResponseForbidden(
            "You are not allowed to create drivers"
        )

    if request.method == 'POST':

        bus_id =request.POST.get('bus_id')
        password =request.POST.get('password')


        # Check bus already exists
        check_bus =Driver.objects.filter(bus_id=bus_id).first()

        if check_bus:
            return render(request, 'create_driver.html', {
                'error': 'Bus ID already exists'
            })

        # Save new driver
        Driver.objects.create(
            bus_id=bus_id,
            password=make_password(password),

        )

        return render(request, 'create_driver.html', {
            'success': 'Driver created successfully'
        })

    return render(request, 'create_driver.html')





@staff_member_required
@login_required
# Create Depo Account (One Time)
def create_depo(request):


    if not request.user.is_superuser:
        return HttpResponseForbidden(
            "You are not allowed to create drivers"
        )

    if request.method == 'POST':

        depo_name = request.POST.get('depo_name')
        password = request.POST.get('password')

        # Check already exists
        if Depo.objects.filter(depo_name=depo_name).exists():
            messages.error(request, "Depo already created")
            return redirect('create_depo')

        # Save securely
        Depo.objects.create(
            depo_name=depo_name,
            password=password
        )

        messages.success(request, "Depo account created successfully")
        return redirect('depo_login')

    return render(request, 'create_depo.html')





@staff_member_required
@login_required
def reset_depo_password(request):


    if not request.user.is_superuser:
        return HttpResponseForbidden(
            "You are not allowed to create drivers"
        )

    if request.method == 'POST':
        depo_name = request.POST.get('depo_name')
        new_password = request.POST.get('new_password')

        try:
            # find depo
            depo =Depo.objects.get(depo_name=depo_name)

            # hash and save new password
            depo.password =make_password(new_password)
            depo.save()

            messages.success(request, "Password reset successful")

        except Depo.DoesNotExist:
            messages.error(request, "Depo not found")

    return render(request, 'reset_depo_password.html')





@staff_member_required
@login_required(login_url='depo_login')
def admin_logout(request):
    logout(request)
    return redirect('admin_login')




@staff_member_required
@login_required
def reset_driver_password(request):


    if not request.user.is_superuser:
        return HttpResponseForbidden(
            "You are not allowed to create drivers"
        )

    if request.method == 'POST':
        bus_id =request.POST.get('bus_id')
        new_password =request.POST.get('new_password')

        driver =Driver.objects.filter(bus_id=bus_id).first()

        if driver:
            driver.password =make_password(new_password)   # hash password
            driver.save()
            messages.success(request, "Password reset successful")
            return redirect('reset_driver_password')   # your driver login page
        else:
            messages.error(request, "Bus ID not found")

    return render(request, 'reset_driver_password.html')





# *********************************************************************


#               ADMIN WORK END HERE


# **********************************************************************




# =====================================================

              # DEPO WORK

# =====================================================
logger = logging.getLogger(__name__)

@ratelimit(key='ip', rate='5/m', method='POST', block=True)
def depo_login(request):

    if request.method == 'POST':

        depo_name = request.POST.get(
            'depo_name',
            ''
        ).strip()

        password = request.POST.get(
            'password',
            ''
        )

        # -----------------------------
        # Validate input
        # -----------------------------

        if not depo_name or not password:

            messages.error(
                request,
                "Invalid depo name or password."
            )

            return render(
                request,
                'depo_login.html'
            )

        # -----------------------------
        # Find depot
        # -----------------------------

        depo = Depo.objects.filter(
            depo_name__iexact=depo_name
        ).first()

        # -----------------------------
        # Verify password
        # -----------------------------

        if depo and check_password(
            password,
            depo.password
        ):

            # Destroy old session
            request.session.flush()

            # Create authenticated session
            request.session['authenticated'] = True
            request.session['role'] = 'depo'
            request.session['depo_id'] = depo.pk

            logger.info(
                "Successful depot login: %s",
                depo.depo_name
            )

            return redirect(
                'depo_dashboard'
            )

        # -----------------------------
        # Failed login
        # -----------------------------

        logger.warning(
            "Failed depot login attempt."
        )

        messages.error(
            request,
            "Invalid depo name or password."
        )

    return render(
        request,
        'depo_login.html'
    )






# DEPO LOGIN SECURED CODE

from functools import wraps

def depo_login_required(view_func):
    @wraps(view_func)
    def wrapper(request, *args, **kwargs):

        # Check authentication
        if request.session.get('authenticated') is not True:
            return redirect('depo_login')

        # Check role
        if request.session.get('role') != 'depo':
            return HttpResponseForbidden(
                "Depo access required."
            )

        # Check depot ID
        depo_id = request.session.get('depo_id')

        if not depo_id:
            request.session.flush()
            return redirect('depo_login')

        # Continue
        return view_func(
            request,
            *args,
            **kwargs
        )

    return wrapper





@depo_login_required
# Dashboard
def depo_dashboard(request):

    depo_id = request.session.get('depo_id')

    depo = Depo.objects.filter(
        id=depo_id
    ).first()

    if not depo:
        request.session.flush()
        return redirect('depo_login')

    return render(
        request,
        'depo_dashboard.html',
        {
            'depo': depo
        }
    )





@depo_login_required
# Logout
def depo_logout(request):

    request.session.flush()

    return redirect('depo_login')




def show_depo_bus(request):

    depo_id = request.session.get('depo_id')

    depo = Depo.objects.filter(
        id=depo_id
    ).first()

    if not depo:
        request.session.flush()
        return redirect('depo_login')

    buses = Add_bus.objects.filter(
        depo=depo
    ).order_by('bus_id')

    for bus in buses:
        bus.live_status = get_bus_status(bus)

    return render(
        request,
        'show_depo_bus.html',
        {
            'buses': buses,
            'depo': depo
        }
    )



@depo_login_required
def assign_bus(request, bus_id):

    depo_id = request.session.get('depo_id')

    # Get the logged-in depot
    depo = get_object_or_404(
        Depo,
        id=depo_id
    )

    # IMPORTANT:
    # Only allow this depot to access its own bus
    bus = get_object_or_404(
        Add_bus,
        id=bus_id,
        depo=depo
    )

    # Check if already assigned
    existing = BusAssignment.objects.filter(
        bus=bus,
        completed_at__isnull=True
    ).first()

    if existing:
        messages.warning(
            request,
            "This bus is already assigned."
        )

        return redirect(
            'show_depo_bus'
        )

    # Create assignment
    BusAssignment.objects.create(
        bus=bus,
        depo=depo
    )

    messages.success(
        request,
        "Bus assigned successfully."
    )

    return redirect(
        f"{reverse('show_depo_bus')}?depo={depo_id}"
    )


@depo_login_required
def complete_bus(request, bus_id):

    if 'depo_id' not in request.session:
        return redirect('depo_login')

    depo_id = request.session.get('depo_id')

    # Get the logged-in depot
    depo = get_object_or_404(
        Depo,
        id=depo_id
    )

    bus = get_object_or_404(
        Add_bus,
        id=bus_id,
        depo=depo
    )

    assignment = BusAssignment.objects.filter(
        bus=bus,
        completed_at__isnull=True
    ).first()

    if assignment:

        assignment.completed_at = timezone.now()
        assignment.status = "completed"
        assignment.save()


    else:

        messages.warning(
            request,
            "This bus is not currently assigned."
        )

    return redirect(f"{reverse('show_depo_bus')}?depo={depo_id}")





def get_bus_status(bus):

    assignment = BusAssignment.objects.filter(
        bus=bus,
        completed_at__isnull=True
    ).order_by('-assigned_at').first()

    # No assignment
    if not assignment:
        return "not_assigned"

    # 2 minutes has not passed
    check_time = assignment.assigned_at + timedelta(minutes=2)

    if timezone.now() < check_time:
        return "checking"

    # Find driver's live location
    live_location = DriverLiveLocation.objects.filter(
        bus_id=bus.bus_id
    ).first()

    # Driver is using the same bus
    if live_location:

        if live_location.bus_id == bus.bus_id:
            return "working"

    # No matching live location
    return "not_working"





@depo_login_required
def add_bus(request):

    # Get logged-in depot from session
    depo_id = request.session.get('depo_id')

    # Make sure depot still exists
    depo = get_object_or_404(
        Depo,
        id=depo_id
    )

    # Active cities for the form
    cities = City.objects.filter(
        is_active=True
    ).order_by("name")

    if request.method == 'POST':

        bus_id = request.POST.get(
            'bus_id',
            ''
        ).strip()

        starting_from = request.POST.get(
            'starting_from',
            ''
        ).strip()

        stop_to = request.POST.get(
            'stop_to',
            ''
        ).strip()

        via_city_ids = request.POST.getlist(
            'via_to'
        )

        depature_time = request.POST.get(
            'depature_time'
        )

        # -----------------------------
        # Validate required fields
        # -----------------------------

        if not bus_id or not starting_from or not stop_to or not depature_time:

            messages.error(
                request,
                "Please fill all required fields."
            )

            return render(
                request,
                'add_bus.html',
                {
                    'cities': cities
                }
            )

        # -----------------------------
        # Check duplicate bus
        # -----------------------------

        if Add_bus.objects.filter(
            depo=depo,
            bus_id=bus_id,
            starting_from=starting_from,
            stop_to=stop_to,
            depature_time=depature_time
        ).exists():

            messages.error(
                request,
                "Bus already exists!"
            )

        else:

            # -----------------------------
            # Create bus
            # -----------------------------

            bus = Add_bus.objects.create(
                depo=depo,
                bus_id=bus_id,
                starting_from=starting_from,
                stop_to=stop_to,
                depature_time=depature_time
            )

            # -----------------------------
            # Add multiple via cities
            # -----------------------------

            if via_city_ids:
                bus.via_to.set(
                    via_city_ids
                )

            messages.success(
                request,
                "Bus added successfully!"
            )

    return render(
        request,
        'add_bus.html',
        {
            'cities': cities,
            'depo': depo
        }
    )





@depo_login_required
def update_bus(request, id):

    # =====================================
    # GET LOGGED-IN DEPOT
    # =====================================

    depo_id = request.session.get('depo_id')

    depo = get_object_or_404(
        Depo,
        id=depo_id
    )

    # =====================================
    # GET ONLY THIS DEPOT'S BUS
    # =====================================

    add_bus = get_object_or_404(
        Add_bus,
        id=id,
        depo=depo
    )

    # =====================================
    # ACTIVE CITIES
    # =====================================

    cities = City.objects.filter(
        is_active=True
    ).order_by('name')


    # =====================================
    # POST
    # =====================================

    if request.method == "POST":

        bus_id = request.POST.get(
            "bus_id",
            ""
        ).strip()

        starting_from_name = request.POST.get(
            "starting_from",
            ""
        ).strip()

        stop_to_name = request.POST.get(
            "stop_to",
            ""
        ).strip()

        departure_time = request.POST.get(
            "depature_time"
        )

        via_city_ids = request.POST.getlist(
            "via_to"
        )


        # =====================================
        # REQUIRED FIELD VALIDATION
        # =====================================

        if (
            not bus_id
            or not starting_from_name
            or not stop_to_name
            or not departure_time
        ):

            messages.error(
                request,
                "Please fill all required fields."
            )

            return render(
                request,
                "update_bus.html",
                {
                    "add_bus": add_bus,
                    "cities": cities,
                }
            )


        # =====================================
        # VALIDATE STARTING CITY
        # =====================================

        starting_city = City.objects.filter(
            name__iexact=starting_from_name,
            is_active=True
        ).first()

        if not starting_city:

            messages.error(
                request,
                f"Starting city '{starting_from_name}' does not exist."
            )

            return render(
                request,
                "update_bus.html",
                {
                    "add_bus": add_bus,
                    "cities": cities,
                }
            )


        # =====================================
        # VALIDATE STOP CITY
        # =====================================

        stop_city = City.objects.filter(
            name__iexact=stop_to_name,
            is_active=True
        ).first()

        if not stop_city:

            messages.error(
                request,
                f"Destination city '{stop_to_name}' does not exist."
            )

            return render(
                request,
                "update_bus.html",
                {
                    "add_bus": add_bus,
                    "cities": cities,
                }
            )


        # =====================================
        # UPDATE BUS
        # =====================================

        add_bus.bus_id = bus_id

        add_bus.starting_from = starting_city.name

        add_bus.stop_to = stop_city.name

        add_bus.depature_time = departure_time


        # =====================================
        # SAVE BUS
        # =====================================

        add_bus.save()


        # =====================================
        # SAVE VIA CITIES
        # =====================================

        # Remove invalid/inactive city IDs
        valid_city_ids = City.objects.filter(
            id__in=via_city_ids,
            is_active=True
        ).values_list(
            'id',
            flat=True
        )

        add_bus.via_to.set(
            valid_city_ids
        )


        # =====================================
        # SUCCESS
        # =====================================

        messages.success(
            request,
            "Bus updated successfully."
        )

        return redirect(
            "view_bus"
        )


    # =====================================
    # GET
    # =====================================

    return render(
        request,
        "update_bus.html",
        {
            "add_bus": add_bus,
            "cities": cities,
        }
    )





@depo_login_required
def delete_bus(request, id):

    if request.method != 'POST':
        return HttpResponseForbidden(
            "Invalid request"
        )

    # Get logged-in depot
    depo_id = request.session.get('depo_id')

    depo = get_object_or_404(
        Depo,
        id=depo_id
    )

    # Get bus ONLY if it belongs to this depot
    bus = Add_bus.objects.filter(
        id=id,
        depo=depo
    ).first()

    if not bus:
        return HttpResponseForbidden(
            "You are not allowed to delete this bus."
        )

    bus.delete()

    messages.success(
        request,
        "Bus deleted successfully."
    )

    return redirect('view_bus')




@depo_login_required
def view_bus(request):

    # Get logged-in depot
    depo_id = request.session.get('depo_id')

    depo = get_object_or_404(
        Depo,
        id=depo_id
    )

    add_bus = Add_bus.objects.none()

    if request.method == "POST":

        bus_id = request.POST.get(
            "bus_id",
            ""
        ).strip()

        if not bus_id:
            messages.error(
                request,
                "Please enter a bus ID."
            )

            return render(
                request,
                'view_bus.html',
                {
                    "add_bus": add_bus
                }
            )

        # Only search inside logged-in depot
        add_bus = Add_bus.objects.filter(
            depo=depo,
            bus_id__iexact=bus_id
        ).order_by('bus_id')

        if not add_bus.exists():
            messages.error(
                request,
                "Bus not found in your depo!"
            )

    return render(
        request,
        'view_bus.html',
        {
            "add_bus": add_bus
        }
    )


# **************************************************************


#              DEPO USES END

# ***************************************************************






#  API CODE START FROM HERE
#  THIS CODE HELPS TO DEVELOP MOBILE APPS

# ==========================================================================


# DRIVER LOGIN CODE


# ==========================================================================
import datetime




@ratelimit(key='ip', rate='30/m', block=True)
@api_view(['POST'])
def driver_login_api(request):

    bus_id = request.data.get('bus_id')
    password = request.data.get('password')

    driver = Driver.objects.filter(bus_id=bus_id).first()

    # Driver not found
    if not driver:
        return Response({
            "success": False,
            "message": "Invalid bus_id or password"
        }, status=401)

    # Check if account is locked
    if driver.locked_until and driver.locked_until > timezone.now():

        remaining_minutes = int(
            (driver.locked_until - timezone.now()).total_seconds() / 60
        ) + 1

        return Response({
            "success": False,
            "message": f"Account locked. Try again after {remaining_minutes} minutes."
        }, status=403)

    # Password is correct
    if check_password(password, driver.password):

        # Reset failed attempts
        driver.failed_login_attempts = 0
        driver.locked_until = None
        driver.save()

        payload = {
            'driver_id': driver.id,
            'bus_id': driver.bus_id,
            'exp': datetime.datetime.utcnow() + datetime.timedelta(days=7)
        }

        token = jwt.encode(
            payload,
            settings.JWT_SECRET_KEY,
            algorithm='HS256',
        )

        return Response({
            "success": True,
            "token": token,
            "message": "Login successful",
            "bus_id": driver.bus_id,
        })

    # Wrong password
    driver.failed_login_attempts += 1

    if driver.failed_login_attempts >= 5:
        driver.locked_until = timezone.now() + timedelta(minutes=30)

        driver.save()

        return Response({
            "success": False,
            "message": "Too many failed attempts. Account locked for 30 minutes."
        }, status=403)

    driver.save()

    remaining_attempts = 5 - driver.failed_login_attempts

    return Response({
        "success": False,
        "message": f"Invalid bus_id or password. {remaining_attempts} attempts remaining."
    }, status=401)


#=========================================

# USING WRAPPER FOR SECURITY

#=========================================



def driver_jwt_required(view_func):

    @wraps(view_func)
    def wrapper(request, *args, **kwargs):

        auth_header = request.headers.get(
            'Authorization'
        )

        if not auth_header:
            return Response({
                "success": False,
                "message": "Token missing"
            }, status=401)

        try:

            token = auth_header.split(" ")[1]

            payload = jwt.decode(
                token,
                settings.JWT_SECRET_KEY,
                algorithms=['HS256']
            )

            request.driver_id = payload['driver_id']
            request.bus_id = payload['bus_id']

        except Exception:

            return Response({
                "success": False,
                "message": "Invalid token"
            }, status=401)

        return view_func(
            request,
            *args,
            **kwargs
        )

    return wrapper





# DRIVER GIVE BUS DETAILS AND SEND LIVE LOCATION
# DATA SAVED IN DATABASE UNTIL DRIVER LOGOUT


@api_view(['POST'])
@driver_jwt_required
@ratelimit(key='ip', rate='60/m', block=True)

def update_location_api(request):

    print("update_location_api called")

    bus_id = request.bus_id
    print("BUS ID FROM DRIVER:", repr(bus_id))

    trip_id = request.data.get("trip_id")

    starting_from = request.data.get("starting_from")
    stop_to = request.data.get("stop_to")
    depature_time = request.data.get("depature_time")
    latitude = request.data.get("latitude")
    longitude = request.data.get("longitude")
    depo = request.data.get("depo")




    # =========================
    # REQUIRED FIELD CHECK
    # =========================

    if not trip_id:
        return Response({
            "success": False,
            "message": "Trip ID is required"
        })

    if not starting_from or not stop_to or not depature_time:
        return Response({
            "success": False,
            "message": "Please enter all fields"
        })

    if latitude is None or longitude is None:
        return Response({
            "success": False,
            "message": "Location not found"
        })

    # =========================
    # GET EXACT TRIP
    # =========================

    try:
        trip = Add_bus.objects.get(
            id=trip_id,
            bus_id=bus_id
        )

    except Add_bus.DoesNotExist:

        return Response({
            "success": False,
            "message": "Bus trip not found"
        })

    print("FOUND TRIP:", trip.id)

    # =========================
    # GET DRIVER
    # =========================

    try:
        driver = Driver.objects.get(bus_id=bus_id)

    except Driver.DoesNotExist:

        return Response({
            "success": False,
            "message": "Driver not found"
        })

    # =========================
    # GET VIA CITIES
    # =========================

    via_cities = list(
        trip.via_to.values_list("name", flat=True)
    )

    via_to_string = ", ".join(via_cities)

    # =========================
    # UPDATE LIVE LOCATION
    # =========================
    DriverLiveLocation.objects.update_or_create(
        trip_id=trip.id,

        defaults={
            "driver": driver,
            "bus_id": bus_id,
            "starting_from": trip.starting_from,
            "stop_to": trip.stop_to,
            "via_to": via_to_string,
            "depature_time": trip.depature_time,
            "depo": trip.depo,
            "latitude": float(latitude),
            "longitude": float(longitude),
        }
    )



    # =========================
    # WEBSOCKET UPDATE
    # =========================

    channel_layer = get_channel_layer()

    event = {

        "type": "location_update",

        "data": {

            "trip_id": trip.id,

            "bus_id": bus_id,

            "latitude": float(latitude),

            "longitude": float(longitude),

        }
    }

    group_name = f"trip_{trip.id}"

    print("WEBSOCKET EVENT:", event)
    print("GROUP:", group_name)

    async_to_sync(channel_layer.group_send)(
        group_name,
        event
    )

    # =========================
    # CHECK STOPS
    # =========================

    all_stops = BusStop.objects.filter(
        bus_id=bus_id
    )

    for stop in all_stops:

        if is_stop_reached(
            float(latitude),
            float(longitude),
            stop.latitude,
            stop.longitude
        ):

            VisitedStop.objects.get_or_create(

                trip_id=trip.id,

                bus_id=bus_id,

                stop_name=stop.stop_name,

                trip_date=date.today()
            )

    # =========================
    # JWT
    # =========================

    payload = {

        "driver_id": driver.id,

        "bus_id": driver.bus_id,

        "exp": datetime.datetime.utcnow()
        + datetime.timedelta(days=7)

    }

    token = jwt.encode(

        payload,

        settings.JWT_SECRET_KEY,

        algorithm="HS256"
    )

    # =========================
    # RESPONSE
    # =========================

    return Response({

        "success": True,

        "token": token,

        "trip_id": trip.id,

        "bus_id": driver.bus_id.upper(),

        "message": "Location updated successfully"

    })



#  DRIVER LOGOUT CODE
@api_view(['POST'])
@driver_jwt_required

def driver_logout_api(request):

    bus_id = request.bus_id

    if not bus_id:
        return Response(
            {"error": "bus_id is required"},
            status=status.HTTP_400_BAD_REQUEST
        )

    # Delete live tracking data
    DriverLiveLocation.objects.filter(bus_id=bus_id).delete()

    return Response(
        {
            "message": "Driver logged out successfully"},
        status=status.HTTP_200_OK
    )






#  CHECK ACTIVE TRIPS CODE
@api_view(['POST'])
@driver_jwt_required
def check_active_trip(request):

    bus_id = request.data.get("bus_id")

    live_trip = DriverLiveLocation.objects.filter(
        bus_id=bus_id
    ).first()

    if live_trip:

        return Response({
            "active": True,
            "trip": {
                "bus_id": live_trip.bus_id,
                "depo": live_trip.depo,
                "starting_from": live_trip.starting_from,
                "stop_to": live_trip.stop_to,
                "via_to": live_trip.via_to,
                "depature_time": str(live_trip.depature_time),
            }
        })

    return Response({
        "active": False
    })



# ******************************************************************


#              DRIVER API CODE END HERE


# *******************************************************************


# ========================================================

# DROPDOWN SELECTION CODE SHOWN IN DRIVER LOCATION PAGE

@api_view(['POST'])
def get_bus_trips(request, bus_id):

    trips = Add_bus.objects.filter(bus_id=bus_id)

    data = []

    for trip in trips:
        via_cities = list(
            trip.via_to.values_list("name", flat=True)
        )
        data.append({
            "id": trip.id,
            "bus_id": trip.bus_id,
            "starting_from": trip.starting_from,
            "stop_to": trip.stop_to,
            "via_to": via_cities,
            "depature_time": trip.depature_time,
            "depo": trip.depo
        })

    return Response(data)




@api_view(['POST'])
def home_api(request):

    return Response({

        "success": True,
        "message": "Welcome to Bus Tracking System",

    })


# ==============================================================




# ===============================================================

# TRACK LOCATION CODE
# USER CODE START HERE


# ==================================================================



@api_view(['POST'])
def track_location_api(request):

    user_start = request.data.get('starting_from', '').strip().lower()
    user_stop = request.data.get('stop_to', '').strip().lower()

    result = []

    # ==================================================
    # CHECK LIVE BUSES
    # ==================================================

    live_buses = DriverLiveLocation.objects.all()

    for bus in live_buses:

        route = []

        if bus.starting_from:
            route.append(
                bus.starting_from.strip().lower()
            )

        # DriverLiveLocation.via_to is a STRING
        if bus.via_to:
            route.extend(
                place.strip().lower()
                for place in bus.via_to.split(',')
                if place.strip()
            )

        if bus.stop_to:
            route.append(
                bus.stop_to.strip().lower()
            )

        # Check source -> destination order
        if user_start in route and user_stop in route:

            if route.index(user_start) < route.index(user_stop):

                result.append({
                    "trip_id": bus.trip_id,
                    "bus_id": bus.bus_id,
                    "starting_from": bus.starting_from,
                    "via_to": bus.via_to,
                    "stop_to": bus.stop_to,
                    "depature_time": str(bus.depature_time),
                    "latitude": bus.latitude,
                    "longitude": bus.longitude,
                    "live": True,
                })


    # ==================================================
    # CHECK NORMAL BUSES
    # ==================================================

    buses = Add_bus.objects.all()

    for bus in buses:

        # Get ManyToMany city names
        via_cities = list(
            bus.via_to.values_list(
                "name",
                flat=True
            )
        )

        route = []

        if bus.starting_from:
            route.append(
                bus.starting_from.strip().lower()
            )

        # Add via cities
        route.extend(
            place.strip().lower()
            for place in via_cities
            if place
        )

        if bus.stop_to:
            route.append(
                bus.stop_to.strip().lower()
            )

        # Check source -> destination order
        if user_start in route and user_stop in route:

            if route.index(user_start) < route.index(user_stop):

                already_exists = False

                for existing_bus in result:

                    if existing_bus["bus_id"] == bus.bus_id:
                        already_exists = True
                        break

                if not already_exists:

                    result.append({
                        "trip_id": bus.id,
                        "bus_id": bus.bus_id,
                        "starting_from": bus.starting_from,
                        "via_to": via_cities,
                        "stop_to": bus.stop_to,
                        "depature_time": str(bus.depature_time),
                        "latitude": None,
                        "longitude": None,
                        "live": False,
                    })


    # ==================================================
    # SORT BY DEPARTURE TIME
    # ==================================================

    result = sorted(
        result,
        key=lambda x: x["depature_time"]
    )

    return Response(result)





# SEARCH BUS CODE USING USER ENTERED DATA
# STARTING AND DESTINATION

@api_view(['POST'])
def search_bus_api(request):

    starting_from = request.data.get('starting_from')
    stop_to = request.data.get('stop_to')

    if not starting_from or not stop_to:
        return Response({
            "success": False,
            "message": "Please enter all fields"
        })

    buses = Add_bus.objects.all().order_by('depature_time')

    result = []

    for bus in buses:

        # =========================
        # GET VIA CITY NAMES
        # =========================
        via_cities = list(
            bus.via_to.values_list("name", flat=True)
        )

        # =========================
        # BUILD COMPLETE ROUTE
        # =========================
        stops = []

        if bus.starting_from:
            stops.append(bus.starting_from.strip())

        stops.extend(
            city.strip()
            for city in via_cities
            if city
        )

        if bus.stop_to:
            stops.append(bus.stop_to.strip())

        # =========================
        # LOWERCASE FOR COMPARISON
        # =========================
        stops_lower = [s.lower() for s in stops]

        source = starting_from.strip().lower()
        destination = stop_to.strip().lower()

        # =========================
        # CHECK ROUTE
        # =========================
        if source in stops_lower and destination in stops_lower:

            source_index = stops_lower.index(source)
            destination_index = stops_lower.index(destination)

            # Source must come before destination
            if source_index < destination_index:

                # =========================
                # CHECK LIVE BUS
                # =========================
                live_bus = DriverLiveLocation.objects.filter(
                    trip_id=bus.id
                ).first()

                # =========================
                # LIVE BUS
                # =========================
                if live_bus:

                    result.append({
                        "trip_id": bus.id,
                        "bus_id": bus.bus_id,
                        "starting_from": bus.starting_from,
                        "via_to": via_cities,
                        "stop_to": bus.stop_to,
                        "depature_time": str(bus.depature_time),
                        "latitude": live_bus.latitude,
                        "longitude": live_bus.longitude,
                        "live": True
                    })

                # =========================
                # BUS NOT LIVE
                # =========================
                else:

                    result.append({
                        "trip_id": bus.id,
                        "bus_id": bus.bus_id,
                        "starting_from": bus.starting_from,
                        "via_to": via_cities,
                        "stop_to": bus.stop_to,
                        "depature_time": str(bus.depature_time),
                        "latitude": None,
                        "longitude": None,
                        "live": False
                    })

    return Response(result)

# ******************************************************************************


# USER CODE END HERE


# ******************************************************************************




# $$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$
#   DROPDOWN SELECTION CODE


@api_view(['GET'])
def all_locations(request):

    locations = set()

    buses = Add_bus.objects.all()

    for bus in buses:

        if bus.starting_from:
            locations.add(bus.starting_from.strip())

        if bus.stop_to:
            locations.add(bus.stop_to.strip())

        for stop in bus.via_to.values_list("name", flat=True):
            if stop:
                locations.add(stop.strip())

    return Response(sorted(locations))




# $$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$$



# ====================================================


# TRIP REPORT CODE


# ====================================================


from geopy.distance import geodesic




from .models import (
    Add_bus,
    DriverLiveLocation,
    BusStop,
    VisitedStop,
    TripException
)





def is_stop_reached(bus_lat, bus_lon, stop_lat, stop_lon):

    distance = geodesic(
        (bus_lat, bus_lon),
        (stop_lat, stop_lon)
    ).meters

    return distance <= 200






@api_view(['POST'])
@driver_jwt_required
def end_trip_api(request):


    trip_id = request.data.get("trip_id")



    driver_location = DriverLiveLocation.objects.filter(
         trip_id=trip_id).first()

    if not trip_id:
        return Response({
            "success": False,
            "message": "Bus not found"
        })

    # get exact bus information from trip
    bus_id = driver_location.bus_id


    via_stops = [
        stop.strip()
        for stop in driver_location.via_to.split(',')
        if stop.strip()
    ]

    assigned_route = (
        [driver_location.starting_from]
        + via_stops
        + [driver_location.stop_to]
    )

    visited_stops = list(
        VisitedStop.objects.filter(
            trip_id=trip_id,
            trip_date=date.today()
        ).values_list(
            'stop_name',
            flat=True
        )
    )

    remaining_stops = [
        stop
        for stop in assigned_route
        if stop not in visited_stops
    ]

    if remaining_stops:

        TripException.objects.create(
            bus_id=bus_id,

            depo=driver_location.depo,

            assigned_route=" -> ".join(
                assigned_route
            ),
            completed_route=" -> ".join(
                visited_stops
            ),
            remaining_route=" -> ".join(
                remaining_stops
            )
        )

    return Response({
        "success": True,
        "message": "Trip ended successfully"
    })



# ***********************************************************8


# TRIP REPORT CODE IS END HERE


# ***********************************************************8

@depo_login_required
def add_stop(request):

    # =====================================
    # GET LOGGED-IN DEPOT
    # =====================================

    depo_id = request.session.get('depo_id')

    depo = get_object_or_404(
        Depo,
        id=depo_id
    )

    # =====================================
    # ACTIVE CITIES
    # =====================================

    cities = City.objects.filter(
        is_active=True
    ).order_by("name")

    if request.method == "POST":

        stop_name = request.POST.get(
            "stop_name",
            ""
        ).strip()

        sequence_no = request.POST.get(
            "sequence_no",
            ""
        ).strip()

        bus_id = request.POST.get(
            "bus_id",
            ""
        ).strip()

        latitude = request.POST.get(
            "latitude",
            ""
        ).strip()

        longitude = request.POST.get(
            "longitude",
            ""
        ).strip()


        # =====================================
        # REQUIRED FIELDS
        # =====================================

        if not all([
            stop_name,
            sequence_no,
            bus_id,
            latitude,
            longitude
        ]):

            messages.error(
                request,
                "Please fill out all fields."
            )

            return redirect("add_stop")


        # =====================================
        # FIND BUS ONLY IN LOGGED-IN DEPOT
        # =====================================

        bus = Add_bus.objects.filter(
            bus_id__iexact=bus_id,
            depo=depo
        ).first()

        if not bus:

            messages.error(
                request,
                f"Bus ID '{bus_id}' does not belong to your depo."
            )

            return redirect("add_stop")


        # =====================================
        # VALIDATE CITY
        # =====================================

        city = City.objects.filter(
            name__iexact=stop_name,
            is_active=True
        ).first()

        if not city:

            messages.error(
                request,
                "Please select a valid city from the suggestions."
            )

            return redirect("add_stop")


        # =====================================
        # VALIDATE NUMBERS
        # =====================================

        try:

            latitude = float(latitude)

            longitude = float(longitude)

            sequence_no = int(sequence_no)

        except (ValueError, TypeError):

            messages.error(
                request,
                "Latitude, longitude and sequence number must be valid numbers."
            )

            return redirect("add_stop")


        # =====================================
        # VALIDATE LATITUDE
        # =====================================

        if not -90 <= latitude <= 90:

            messages.error(
                request,
                "Invalid latitude."
            )

            return redirect("add_stop")


        # =====================================
        # VALIDATE LONGITUDE
        # =====================================

        if not -180 <= longitude <= 180:

            messages.error(
                request,
                "Invalid longitude."
            )

            return redirect("add_stop")


        # =====================================
        # VALIDATE SEQUENCE
        # =====================================

        if sequence_no < 1:

            messages.error(
                request,
                "Sequence number must be greater than 0."
            )

            return redirect("add_stop")


        # =====================================
        # CHECK DUPLICATE STOP
        # =====================================

        if BusStop.objects.filter(
            bus_id=bus.bus_id,
            stop_name__iexact=city.name,
            sequence_no=sequence_no
        ).exists():

            messages.error(
                request,
                "This stop already exists for this bus and sequence number."
            )

            return redirect("add_stop")


        # =====================================
        # CREATE BUS STOP
        # =====================================

        BusStop.objects.create(
            bus_id=bus.bus_id,
            stop_name=city.name,
            latitude=latitude,
            longitude=longitude,
            sequence_no=sequence_no
        )


        messages.success(
            request,
            "Bus stop added successfully."
        )

        return redirect("add_stop")


    return render(
        request,
        "add_stop.html",
        {
            "cities": cities,
            "depo": depo
        }
    )


# ============================================
# DEPO USER TRIP ERROR CODE
#=============================================


@depo_login_required
def trip_errors(request):

    # Get logged-in depot ID from session
    depo_id = request.session.get('depo_id')

    # Make sure the depot still exists
    depo = get_object_or_404(
        Depo,
        id=depo_id
    )

    # Only show trip errors belonging to this depot
    data = TripException.objects.filter(
        depo=depo
    ).order_by(
        '-created_at'
    )

    return render(
        request,
        'trip_error.html',
        {
            'data': data
        }
    )




# =============================================

# PRIVACY POLICY

# =============================================

def privacy_policy(request):
    return render(request,'privacy-policy.html')



def terms(request):
    return render(request,'term.html')



def about(request):
    return render(request,'about.html')




@api_view(['GET'])
def get_live_location(request, trip_id):

    location = DriverLiveLocation.objects.filter(
        trip_id=int(trip_id)
    ).first()

    if not location:
        return Response({
            "success": False
        })

    stops = BusStop.objects.filter(
        bus_id=location.bus_id
    ).order_by("sequence_no")

    stop_data = []

    for stop in stops:
        stop_data.append({
            "name": stop.stop_name,
            "latitude": stop.latitude,
            "longitude": stop.longitude,
            "sequence_no": stop.sequence_no,
        })

    return Response({
        "success": True,
        "latitude": location.latitude,
        "longitude": location.longitude,
    })


#=======================================================
#=======================================================
#=======================================================

@staff_member_required
@login_required
def manage_stops(request):

    if not request.user.is_superuser:
        return HttpResponseForbidden(
            "You are not allowed to view stops"
        )

    bus_id = request.GET.get("bus_id", "").strip()

    stops = []

    if bus_id:
        stops = BusStop.objects.filter(
            bus_id__iexact=bus_id
        ).order_by("sequence_no")

    return render(
        request,
        "manage_stops.html",
        {
            "bus_id": bus_id,
            "stops": stops,
        }
    )





@staff_member_required
@login_required
def update_stop(request, stop_id):

    if not request.user.is_superuser:
        return HttpResponseForbidden(
            "You are not allowed to update stops"
        )

    stop = get_object_or_404(
        BusStop,
        id=stop_id
    )

    cities = City.objects.filter(
        is_active=True
    ).order_by("name")

    if request.method == "POST":

        stop.bus_id = request.POST.get("bus_id")
        stop.stop_name = request.POST.get("stop_name")
        stop.sequence_no = request.POST.get("sequence_no")
        stop.latitude = request.POST.get("latitude")
        stop.longitude = request.POST.get("longitude")

        stop.save()

        return redirect(
            f"/manage_stops/?bus_id={stop.bus_id}"
        )

    return render(
        request,
        "update_stop.html",
        {
            "stop": stop,
            "cities": cities,
        }
    )





@staff_member_required
@login_required
def delete_stop(request, stop_id):

    if not request.user.is_superuser:
        return HttpResponseForbidden(
            "You are not allowed to delete stops"
        )

    stop = get_object_or_404(
        BusStop,
        id=stop_id
    )

    bus_id = stop.bus_id

    if request.method == "POST":
        stop.delete()

        return redirect(
            f"/manage_stops/?bus_id={bus_id}"
        )

    return HttpResponseForbidden(
        "Invalid request"
    )

# =========================================
# ==========================================
# SHOW BUS STOPS BY BUS ID
# ==========================================
@depo_login_required
def bus_stop_list(request):

    # =====================================
    # GET LOGGED-IN DEPOT
    # =====================================

    depo_id = request.session.get('depo_id')

    depo = get_object_or_404(
        Depo,
        id=depo_id
    )

    # =====================================
    # GET BUS ID
    # =====================================

    bus_id = request.GET.get(
        "bus_id",
        ""
    ).strip()

    stops = BusStop.objects.none()

    if bus_id:

        # =====================================
        # CHECK BUS BELONGS TO THIS DEPOT
        # =====================================

        bus = Add_bus.objects.filter(
            bus_id__iexact=bus_id,
            depo=depo
        ).first()

        if not bus:

            messages.error(
                request,
                f"Bus ID '{bus_id}' does not belong to your depo."
            )

            return redirect(
                "bus_stop_list"
            )

        # =====================================
        # GET STOPS FOR VERIFIED BUS
        # =====================================

        stops = BusStop.objects.filter(
            bus_id__iexact=bus.bus_id
        ).order_by(
            "sequence_no"
        )

    return render(
        request,
        "bus_stop_list.html",
        {
            "stops": stops,
            "bus_id": bus_id,
        }
    )



# ==========================================
# UPDATE BUS STOP
# ==========================================
@depo_login_required
def update_bus_stop(request, stop_id):

    # =====================================
    # GET LOGGED-IN DEPOT
    # =====================================

    depo_id = request.session.get('depo_id')

    depo = get_object_or_404(
        Depo,
        id=depo_id
    )

    # =====================================
    # GET STOP
    # =====================================

    stop = get_object_or_404(
        BusStop,
        id=stop_id
    )

    # =====================================
    # VERIFY STOP BELONGS TO THIS DEPOT
    # =====================================

    bus = Add_bus.objects.filter(
        bus_id__iexact=stop.bus_id,
        depo=depo
    ).first()

    if not bus:

        return HttpResponseForbidden(
            "You are not allowed to modify this bus stop."
        )

    # =====================================
    # POST
    # =====================================

    if request.method == "POST":

        new_bus_id = request.POST.get(
            "bus_id",
            ""
        ).strip()

        stop_name = request.POST.get(
            "stop_name",
            ""
        ).strip()

        latitude_value = request.POST.get(
            "latitude",
            ""
        ).strip()

        longitude_value = request.POST.get(
            "longitude",
            ""
        ).strip()

        sequence_value = request.POST.get(
            "sequence_no",
            ""
        ).strip()

        # =====================================
        # REQUIRED FIELDS
        # =====================================

        if not all([
            new_bus_id,
            stop_name,
            latitude_value,
            longitude_value,
            sequence_value
        ]):

            messages.error(
                request,
                "Please fill out all fields."
            )

            return render(
                request,
                "update_bus_stop.html",
                {
                    "stop": stop
                }
            )

        # =====================================
        # VERIFY NEW BUS BELONGS TO DEPOT
        # =====================================

        new_bus = Add_bus.objects.filter(
            bus_id__iexact=new_bus_id,
            depo=depo
        ).first()

        if not new_bus:

            messages.error(
                request,
                f"Bus ID '{new_bus_id}' does not belong to your depo."
            )

            return render(
                request,
                "update_bus_stop.html",
                {
                    "stop": stop
                }
            )

        # =====================================
        # VALIDATE CITY
        # =====================================

        city = City.objects.filter(
            name__iexact=stop_name,
            is_active=True
        ).first()

        if not city:

            messages.error(
                request,
                "Please select a valid city."
            )

            return render(
                request,
                "update_bus_stop.html",
                {
                    "stop": stop
                }
            )

        # =====================================
        # VALIDATE NUMBERS
        # =====================================

        try:

            latitude = float(latitude_value)

            longitude = float(longitude_value)

            sequence_no = int(sequence_value)

        except (ValueError, TypeError):

            messages.error(
                request,
                "Please enter valid latitude, longitude and sequence number."
            )

            return render(
                request,
                "update_bus_stop.html",
                {
                    "stop": stop
                }
            )

        # =====================================
        # VALIDATE COORDINATES
        # =====================================

        if not -90 <= latitude <= 90:

            messages.error(
                request,
                "Invalid latitude."
            )

            return render(
                request,
                "update_bus_stop.html",
                {
                    "stop": stop
                }
            )

        if not -180 <= longitude <= 180:

            messages.error(
                request,
                "Invalid longitude."
            )

            return render(
                request,
                "update_bus_stop.html",
                {
                    "stop": stop
                }
            )

        if sequence_no < 1:

            messages.error(
                request,
                "Sequence number must be greater than 0."
            )

            return render(
                request,
                "update_bus_stop.html",
                {
                    "stop": stop
                }
            )

        # =====================================
        # UPDATE STOP
        # =====================================

        stop.bus_id = new_bus.bus_id
        stop.stop_name = city.name
        stop.latitude = latitude
        stop.longitude = longitude
        stop.sequence_no = sequence_no

        stop.save()

        messages.success(
            request,
            "Bus stop updated successfully."
        )

        return redirect(
            f"/bus-stops/?bus_id={new_bus.bus_id}"
        )

    # =====================================
    # GET
    # =====================================

    return render(
        request,
        "update_bus_stop.html",
        {
            "stop": stop
        }
    )


# ==========================================
# DELETE BUS STOP
# ==========================================
@depo_login_required
def delete_bus_stop(request, stop_id):

    # =====================================
    # GET LOGGED-IN DEPOT
    # =====================================

    depo_id = request.session.get('depo_id')

    depo = get_object_or_404(
        Depo,
        id=depo_id
    )

    # =====================================
    # GET STOP
    # =====================================

    stop = get_object_or_404(
        BusStop,
        id=stop_id
    )

    bus_id = stop.bus_id

    # =====================================
    # VERIFY STOP BELONGS TO THIS DEPOT
    # =====================================

    bus = Add_bus.objects.filter(
        bus_id__iexact=bus_id,
        depo=depo
    ).first()

    if not bus:

        return HttpResponseForbidden(
            "You are not allowed to delete this bus stop."
        )

    # =====================================
    # ONLY DELETE USING POST
    # =====================================

    if request.method != "POST":

        return HttpResponseForbidden(
            "Invalid request."
        )

    # =====================================
    # DELETE
    # =====================================

    stop.delete()

    messages.success(
        request,
        "Bus stop deleted successfully."
    )

    return redirect(
        f"/bus-stops/?bus_id={bus_id}"
    )




# =======================================
# =======================================


