import json, time, urllib.request, urllib.error

def post(url, body, token=None):
    headers = {'Content-Type': 'application/json'}
    if token:
        headers['Authorization'] = 'Bearer ' + token
    request = urllib.request.Request(url, json.dumps(body).encode(), headers)
    try:
        with urllib.request.urlopen(request, timeout=10) as response:
            return response.status, json.load(response)
    except urllib.error.HTTPError as error:
        return error.code, error.read().decode()[:300]

def check(step, result, expected):
    status, data = result
    print('OK  ' if status == expected else 'FAIL', step, status)
    if status != expected:
        raise SystemExit(data)
    return data

name = 'organizer%d' % time.time()
user = {'username': name, 'email': name + '@example.com',
        'password': 'Str0ng-Pass-123', 'role': 'organizer'}

check('register', post('http://127.0.0.1:8001/api/users/register/', user), 201)
login = check('login', post('http://127.0.0.1:8001/api/users/login/', user), 200)
event = {'title': 'Demo event', 'location': 'Main hall', 'status': 'published',
         'start_date': '2027-02-01T10:00:00Z', 'end_date': '2027-02-01T12:00:00Z'}
check('create event', post('http://127.0.0.1:8002/api/events/', event, login['access']), 201)
print('The two services work together.')
