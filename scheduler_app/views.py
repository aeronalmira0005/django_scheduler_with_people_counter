from django.shortcuts import render, redirect
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.decorators import login_required
from django.http import JsonResponse
from django.views.decorators import gzip
from django.http import StreamingHttpResponse

from os import listdir
from os.path import isfile, join
import os

import datetime

import pandas as pd

import numpy as np
import cv2
import threading

import sqlalchemy as sa

from django.db import connection
from django.conf import settings

user = settings.DATABASES['default']['USER']
password = settings.DATABASES['default']['PASSWORD']
database_name = settings.DATABASES['default']['NAME']
host = settings.DATABASES['default']['HOST']
port = settings.DATABASES['default']['PORT']

database_url = 'mysql://{user}:{password}@{host}:{port}/{database_name}'.format(
    user = user,
    password = password,
    database_name = database_name,
    host = host,
    port = port
)
engine = sa.create_engine(database_url, echo=False)

cursor = connection.cursor()

def login_page(request):
    data_dict = {'title': 'Login'}
  
    if(request.user.is_authenticated):
        return redirect('dashboard_page')
    
    else:
        if request.method == "POST":
            username = request.POST["username"]
            password = request.POST["password"]
            user = authenticate(username = username, password = password)
            print(user)
            if user is not None:
                login(request, user)
                return redirect('dashboard_page')
            
        else:
            return render(request, 'login_page.html', data_dict)
        
        return render(request, 'login_page.html', data_dict)

@login_required
def dashboard_page(request):
    data_dict = {'title': 'Dashboard'}

    cwd = os.getcwd()
    cwd = cwd.replace('\\','/')

    file_list = listdir(cwd + "/../csv_schedule_project_dashboard")
    csv_file_name_list = [filename.replace(".csv", "") for filename in file_list if filename.endswith("csv")]

    if (len(csv_file_name_list) > 0):
    
        inserted_file_list = pd.read_sql("SELECT DISTINCT(tb1.source_file) FROM dashboard_raw tb1", engine)

        for filename in csv_file_name_list:   
            if(filename not in inserted_file_list['source_file'].tolist()):
                with open(cwd + "/../csv_schedule_project_dashboard/" + filename + ".csv", 'r', encoding='utf-16') as f:
                    contents = pd.read_csv(f, header = 0, sep = '\t')
                    contents = contents.drop("TIMESTAMP", axis='columns')
                    # CHANGE COLUMN NAME OF EXCEL FILE TO COLUMN NAME IN SQL DASHBOARD_RAW TABLE
                    contents = contents.rename(columns={
                                                    'Active Power (W)': 'power',
                                                    'Energy- (kWh) ': 'negative_energy',
                                                    'Energy+ (kWh)': 'positive_energy',
                                                    'F (Hz)': 'frequency',
                                                    'Reactive Power (Var)': 'reactive_power',
                                                    'PF': 'power_factor',
                                                    'Current (I)': 'current',
                                                    'Voltage (V)': 'voltage'})
                    contents[["source_file"]] = filename
                    
                    # CHANGE FORMAT OF FILE MNAME DATE FROM DD-MM-YYYY TO MM-DD-YYYY
                    contents['date'] = pd.to_datetime(filename[0:10], format="%d-%m-%Y")
                    contents['date'] = contents['date'].dt.strftime('%m-%d-%Y')

                    table_count = pd.read_sql("SELECT COUNT(*) FROM dashboard_raw", engine)

                    contents['id'] = contents.index + int(table_count.iloc[0]) + 1

                    # SAVE TO DASHBOARD_RAW_TABLE
                    contents[['power', 'negative_energy', 'positive_energy',
                              'frequency', 'reactive_power', 'power_factor',
                              'current', 'voltage']] = contents[['power', 'negative_energy', 'positive_energy',
                                                        'frequency', 'reactive_power', 'power_factor',
                                                        'current', 'voltage']].apply(lambda x: pd.to_numeric(x, errors='coerce')).fillna(0)

                    contents.to_sql('dashboard_raw', engine, if_exists='append', method='multi', index=False)
    
    # DAILY USAGE CHART
    cursor.execute(f"""SELECT 
                            *
                       FROM dashboard_raw tb1""")
    
    dashboard_raw_data_df = pd.DataFrame(cursor.fetchall())
    dashboard_raw_data_df.columns = [column_desc[0] for column_desc in cursor.description]
    
    dashboard_power_raw = dashboard_raw_data_df[['date', 'power']].copy()
    dashboard_power_raw['date'] = pd.to_datetime(dashboard_power_raw['date'], format="%m-%d-%Y")
    dashboard_power_raw['date'] = dashboard_power_raw['date'].dt.strftime('%d-%b-%y')

    dashboard_power_raw['power'] = pd.to_numeric(dashboard_power_raw['power'])

    data_dict['dashboard_power_usage'] = dashboard_power_raw.values.tolist()\

    # CONSUMED PER MONTH CHART
    data_dict['dashboard_consumed_per_month'] = []

    year_now = str(datetime.datetime.now().date())[0:4]

    cursor.execute(f"""SELECT MONTHNAME(STR_TO_DATE(tb1.date, '%m-%d-%Y')) AS "month", SUM(tb1.power) AS "consumed_monthly" FROM dashboard_raw tb1
                       WHERE YEAR(STR_TO_DATE(tb1.date, '%m-%d-%Y')) = {int(year_now)}
                       GROUP BY YEAR(STR_TO_DATE(tb1.date, '%m-%d-%Y')), MONTHNAME(STR_TO_DATE(tb1.date, '%m-%d-%Y')), MONTH(STR_TO_DATE(tb1.date, '%m-%d-%Y'))
                       ORDER BY MONTH(STR_TO_DATE(tb1.date, '%m-%d-%Y'))""")
    
    dashboard_raw_data_df = cursor.fetchall()

    for r in dashboard_raw_data_df:
        data_dict['dashboard_consumed_per_month'].append(
            {
                "label": r[0],
                "value": float(r[1])
            }
        )
    
    # CONSUMPTION VARIANCE IN CURRENT MONTH
    month_now = str(datetime.datetime.now().date())[5:7]
    year_now = str(datetime.datetime.now().date())[0:4]

    cursor.execute(f"""SELECT MONTHNAME(STR_TO_DATE(tb1.date, '%m-%d-%Y')) AS "month", SUM(tb1.power) AS "consumed_monthly" FROM dashboard_raw tb1
                       WHERE YEAR(STR_TO_DATE(tb1.date, '%m-%d-%Y')) = {int(year_now)}
                       AND MONTH(STR_TO_DATE(tb1.date, '%m-%d-%Y')) = {int(month_now)}
                       GROUP BY YEAR(STR_TO_DATE(tb1.date, '%m-%d-%Y')), MONTHNAME(STR_TO_DATE(tb1.date, '%m-%d-%Y')), MONTH(STR_TO_DATE(tb1.date, '%m-%d-%Y'))""")

    dashboard_raw_data_df = cursor.fetchall()

    result_month = dashboard_raw_data_df[0][0]
    usage_month_now = dashboard_raw_data_df[0][1]

    variance_usage_month_now = str((dashboard_raw_data_df[0][1] / 1000000) * 100)

    data_dict['dashboard_variance_usage_month_now'] = variance_usage_month_now

    # cursor.execute(f"""SELECT 
    #                         DISTINCT tb1.name,
    #                                  tb2.url
    #                    FROM rooms tb1
    #                    LEFT JOIN cameras tb2 ON tb1.camera = tb2.id
    #                    WHERE tb2.url IS NOT NULL""")
    # room__with_camera_data = cursor.fetchall()
    # data_dict['room__with_camera_data'] = room__with_camera_data 

    return render(request, 'dashboard_page.html', data_dict)

@login_required
def schedules_page(request):
    data_dict = {'title': 'Schedules'}

    cursor.execute(f"""SELECT * FROM rooms""")
    room_data = cursor.fetchall()
    data_dict['room_data'] = room_data

    if request.method == "POST":
        room = request.POST["room"].strip()
        date = request.POST["date"].strip()

        cursor.execute(f"""SELECT 
                            tb1.id,
                            tb2.name,
                            tb1.date,
                            tb1.from_time,
                            tb1.to_time
                       FROM schedules tb1
                       LEFT JOIN rooms tb2 ON tb1.room = tb2.id
                       WHERE tb1.date = '{date}' AND tb1.room = {int(room)}
                       ORDER BY tb1.room, tb1.from_time, tb1.to_time""")
    
        schedule_data = cursor.fetchall()
        data_dict['schedule_data'] = schedule_data 
        
        return render(request, 'schedules_page.html', data_dict)

    date_now = datetime.datetime.now().date()

    cursor.execute(f"""SELECT 
                            tb1.id,
                            tb2.name,
                            tb1.date,
                            tb1.from_time,
                            tb1.to_time
                       FROM schedules tb1
                       LEFT JOIN rooms tb2 ON tb1.room = tb2.id
                       WHERE tb1.date = '{date_now}'
                       ORDER BY tb1.room, tb1.from_time, tb1.to_time""")
    
    schedule_data = cursor.fetchall()
    data_dict['schedule_data'] = schedule_data 
    
    return render(request, 'schedules_page.html', data_dict)

@login_required
def add_schedule_page(request):
    data_dict = {'title': 'Add Schedule'}

    if request.method == "POST":
        date = request.POST["date"].strip()
        from_time = request.POST["from_time"].strip()
        to_time = request.POST["to_time"].strip()
        room = request.POST["room"].strip()

        cursor.execute(f"""INSERT INTO schedules (room, date, from_time, to_time)
                           VALUES({int(room)}, '{date}', '{from_time}', '{to_time}')""")
        return redirect('schedules_page')

    cursor.execute(f"""SELECT * FROM rooms""")
    room_data = cursor.fetchall()
    data_dict['room_data'] = room_data

    return render(request, 'add_schedule_page.html', data_dict)

@login_required
def edit_schedule_page(request, id):
    data_dict = {'title': 'Edit Schedule'}

    if request.method == "POST":
        room = request.POST["room"].strip()
        date = request.POST["date"].strip()
        from_time = request.POST["from_time"].strip()
        to_time = request.POST["to_time"].strip()

        cursor.execute(f"""UPDATE schedules SET
                       date = '{date}', from_time = '{from_time}', to_time = '{to_time}', room = {int(room)}
                       WHERE id = {int(id)}""")

        return redirect('schedules_page')

    cursor.execute(f"""SELECT * FROM schedules
                       WHERE id = {int(id)}""")
    schedule_data = cursor.fetchall()
    data_dict['schedule_data'] = schedule_data

    cursor.execute(f"""SELECT * FROM rooms""")
    room_data = cursor.fetchall()
    data_dict['room_data'] = room_data

    return render(request, 'edit_schedule_page.html', data_dict)

@login_required
def schedules_action_function(request):

    if request.method == "GET":
        data = {}

        schedule_id = request.GET["btn_id"].strip()
        action = request.GET["btn_action"].strip()

        data['action'] = action
        data['schedule_id'] = schedule_id

        if(action == 'delete'):
            cursor.execute(f"""DELETE FROM schedules
                               WHERE id = {int(schedule_id)}""")

        return JsonResponse(data)
    else:
        return redirect('schedules_page')

@login_required
def cameras_page(request):
    data_dict = {'title': 'Cameras'}

    if request.method == "POST":
        search_input = request.POST["search_input"].strip()

        cursor.execute(f"""SELECT * FROM cameras
                           WHERE name LIKE '%{search_input}%' 
                                 OR url LIKE '%{search_input}%'""")
        camera_data = cursor.fetchall()
        data_dict['camera_data'] = camera_data

        cursor.execute(f"""SELECT * FROM cameras
                       WHERE status = 1
                             AND (name LIKE '%{search_input}%' 
                                  OR url LIKE '%{search_input}%')""")
        active_camera_data = cursor.fetchall()
        data_dict['active_camera_data'] = active_camera_data

        cursor.execute(f"""SELECT * FROM cameras
                        WHERE status = 0
                              AND (name LIKE '%{search_input}%' 
                                  OR url LIKE '%{search_input}%')""")
        inactive_camera_data = cursor.fetchall()
        data_dict['inactive_camera_data'] = inactive_camera_data

        return render(request, 'cameras_page.html', data_dict)

    cursor.execute(f"""SELECT * FROM cameras""")
    camera_data = cursor.fetchall()
    data_dict['camera_data'] = camera_data
    
    cursor.execute(f"""SELECT * FROM cameras
                       WHERE status = 1""")
    active_camera_data = cursor.fetchall()
    data_dict['active_camera_data'] = active_camera_data

    cursor.execute(f"""SELECT * FROM cameras
                       WHERE status = 0""")
    inactive_camera_data = cursor.fetchall()
    data_dict['inactive_camera_data'] = inactive_camera_data

    return render(request, 'cameras_page.html', data_dict)

@login_required
def add_camera_page(request):
    data_dict = {'title': 'Add Camera'}

    if request.method == "POST":
        name = request.POST["name"].strip()
        url = request.POST["url"].strip()
        status = request.POST["status"].strip()

        cursor.execute(f"""INSERT INTO cameras (name, url, status)
                           VALUES('{name}', '{url}', {int(status)})""")
        return redirect('cameras_page')
    
    return render(request, 'add_camera_page.html', data_dict)

@login_required
def edit_camera_page(request, id):
    data_dict = {'title': 'Edit Camera'}

    if request.method == "POST":
        name = request.POST["name"].strip()
        url = request.POST["url"].strip()
        status = request.POST["status"].strip()

        cursor.execute(f"""UPDATE cameras SET
                       name = '{name}', url = '{url}', status = {int(status)}
                       WHERE id = {int(id)}""")

        return redirect('cameras_page')

    cursor.execute(f"""SELECT * FROM cameras
                       WHERE id = {int(id)}""")
    camera_data = cursor.fetchall()
    data_dict['camera_data'] = camera_data

    return render(request, 'edit_camera_page.html', data_dict)

@login_required
def cameras_action_function(request):

    if request.method == "GET":
        data = {}

        camera_id = request.GET["btn_id"].strip()
        action = request.GET["btn_action"].strip()

        data['action'] = action
        data['camera_id'] = camera_id

        if(action == 'delete'):
            cursor.execute(f"""DELETE FROM cameras
                               WHERE id = {int(camera_id)}""")

        return JsonResponse(data)
    else:
        return redirect('cameras_page')

@login_required
def rooms_page(request):
    data_dict = {'title': 'Rooms'}

    if request.method == "POST":
        search_input = request.POST["search_input"].strip()

        cursor.execute(f"""SELECT * FROM rooms
                           WHERE name LIKE '%{search_input}%' 
                                 OR camera LIKE '%{search_input}%'""")
        room_data = cursor.fetchall()
        data_dict['room_data'] = room_data

        return render(request, 'rooms_page.html', data_dict)

    cursor.execute(f"""SELECT 
                            tb1.id,
                            tb1.name,
                            tb2.name,
                            tb1.relay1,
                            tb1.relay2,
                            tb1.relay3,
                            tb1.status,
                            tb1.from_time_status,
                            tb2.id
                       FROM rooms tb1
                       LEFT JOIN cameras tb2 ON tb1.camera = tb2.id""")
    room_data = cursor.fetchall()
    data_dict['room_data'] = room_data 

    return render(request, 'rooms_page.html', data_dict)

@login_required
def add_room_page(request):
    data_dict = {'title': 'Add Room'}

    if request.method == "POST":
        name = request.POST["name"].strip()
        camera = request.POST["camera"].strip()
        status = request.POST["status"].strip()

        cursor.execute(f"""INSERT INTO rooms (name, camera, relay1, relay2, relay3, status, from_time_status)
                           VALUES('{name}', '{camera}', '0', '0', '0', {int(status)}, '0')""")
        return redirect('rooms_page')
    
    cursor.execute(f"""SELECT * FROM cameras""")
    camera_data = cursor.fetchall()
    data_dict['camera_data'] = camera_data
    
    return render(request, 'add_room_page.html', data_dict)

@login_required
def edit_room_page(request, id):
    data_dict = {'title': 'Edit Room'}

    if request.method == "POST":
        name = request.POST["name"].strip()
        camera = request.POST["camera"].strip()
        status = request.POST["status"].strip()

        cursor.execute(f"""UPDATE rooms SET
                       name = '{name}', camera = '{camera}', status = {int(status)}
                       WHERE id = {int(id)}""")

        return redirect('rooms_page')

    cursor.execute(f"""SELECT * FROM rooms
                       WHERE id = {int(id)}""")
    room_data = cursor.fetchall()
    data_dict['room_data'] = room_data

    cursor.execute(f"""SELECT * FROM cameras""")
    camera_data = cursor.fetchall()
    data_dict['camera_data'] = camera_data

    return render(request, 'edit_room_page.html', data_dict)

@login_required
def rooms_action_function(request):

    if request.method == "GET":
        data = {}

        room_id = request.GET["btn_id"].strip()
        action = request.GET["btn_action"].strip()

        data['action'] = action
        data['room_id'] = room_id

        if(action == 'delete'):
            cursor.execute(f"""DELETE FROM rooms
                               WHERE id = {int(room_id)}""")

        return JsonResponse(data)
    else:
        return redirect('rooms_page')

@gzip.gzip_page
def live_camera_page(request, id):
    try:
        data_dict = {'title': 'Live Camera'}

        cursor.execute(f"""SELECT url FROM cameras
                       WHERE id = {int(id)}""")
        camera_url = cursor.fetchall()

        open_camera_url = camera_url[0][0]

        if open_camera_url.isdigit():
            open_camera_url = int(open_camera_url)
        else:
            open_camera_url = f"""{str(open_camera_url)}"""

        cam = VideoCamera(open_camera_url)
        return StreamingHttpResponse(gen(cam), content_type="multipart/x-mixed-replace;boundary=frame")
    except:
        pass
    
    return render(request, "live_camera_page.html", data)

#to capture video class
class VideoCamera(object):
    def __init__(self, camera_url):
        print(camera_url)
        self.video = cv2.VideoCapture(camera_url)
        (self.grabbed, self.frame) = self.video.read()
        threading.Thread(target=self.update, args=()).start()

    def __del__(self):
        self.video.release()

    def get_frame(self):
        image = self.frame
        _, jpeg = cv2.imencode('.jpg', image)
        return jpeg.tobytes()

    def update(self):

        # yolo = YOLO('yolov8s.pt', verbose=False)
        # yolo.predict(source="""D:\\Python\\envs\\people-counter\\Lib\\site-packages\\ultralytics\\assets""", save=True, classes=[0])

        while True:
            (self.grabbed, self.frame) = self.video.read()
            if not self.grabbed:
                continue
            # self.results = yolo.track(self.frame, stream=True)

            # for result in self.results:
            #     # get the classes names
            #     classes_names = result.names

            #     # get count of detected people
            #     detections = sv.Detections.from_ultralytics(result)
            #     detections = detections[detections.class_id == 0]
            #     print(f"""Detected People: {str(len(detections.xyxy)-1)}""")

            #     # iterate over each box
            #     for box in result.boxes:

            #         # check if confidence is greater than 40 percent
            #         if box.conf[0] > 0.40:
            #             # get coordinates
            #             [x1, y1, x2, y2] = box.xyxy[0]
            #             # convert to int
            #             x1, y1, x2, y2 = int(x1), int(y1), int(x2), int(y2)

            #             # get the class
            #             cls = int(box.cls[0])

            #             # get the class name
            #             class_name = classes_names[cls]

            #             # get the respective colour
            #             colour = getColours(cls)

            #             # draw the rectangle
            #             cv2.rectangle(self.frame, (x1, y1), (x2, y2), colour, 2)

            #             # put the class name and confidence on the image
            #             cv2.putText(self.frame, f'{classes_names[int(box.cls[0])]} {box.conf[0]:.2f}', (x1, y1), cv2.FONT_HERSHEY_SIMPLEX, 1, colour, 2)

def gen(camera):
    while True:
        frame = camera.get_frame()
        yield (b'--frame\r\n'
               b'Content-Type: image/jpeg\r\n\r\n' + frame + b'\r\n\r\n')

    



def logout_page(request):

    logout(request)
    return redirect('login_page')

