from django.urls import path
from . import views

urlpatterns = [
    # PAGES
    path('', views.login_page, name='login_page'),
    path('logout', views.logout_page, name='logout_page'),
    path('dashboard', views.dashboard_page, name='dashboard_page'),
    path('schedules', views.schedules_page, name='schedules_page'),
    path('cameras', views.cameras_page, name='cameras_page'),
    path('rooms', views.rooms_page, name='rooms_page'),
    path('add_room_page', views.add_room_page, name='add_room_page'),
    path('edit_room_page/<int:id>', views.edit_room_page, name='edit_room_page'),
    path('add_camera_page', views.add_camera_page, name='add_camera_page'),
    path('edit_camera_page/<int:id>', views.edit_camera_page, name='edit_camera_page'),
    path('add_schedule_page', views.add_schedule_page, name='add_schedule_page'),
    path('edit_schedule_page/<int:id>', views.edit_schedule_page, name='edit_schedule_page'),
    path('live_camera_page/<int:id>', views.live_camera_page, name='live_camera_page'),
    

    # FUNCTIONS
    path('rooms_action_function', views.rooms_action_function, name='rooms_action_function'),
    path('cameras_action_function', views.cameras_action_function, name='cameras_action_function'),
    path('schedules_action_function', views.schedules_action_function, name='schedules_action_function'),
]