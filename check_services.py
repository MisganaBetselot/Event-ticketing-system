"""Full demo check. Run from the project folder after `docker compose up --build`."""
import json, subprocess, time, urllib.request, urllib.error

PASSWORD = 'Str0ng-Pass-123'
stamp = int(time.time())


def call(port, path, body=None, token=None):
    headers = {'Content-Type': 'application/json'}
    if token:
        headers['Authorization'] = 'Bearer ' + token
    data = None if body is None else json.dumps(body).encode()
    request = urllib.request.Request(f'http://127.0.0.1:{port}{path}', data, headers)
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            return response.status, json.load(response)
    except urllib.error.HTTPError as error:
        return error.code, error.read().decode()[:300]


def check(step, result, expected):
    status, data = result
    print('OK  ' if status == expected else 'FAIL', step, status)
    if status != expected:
        raise SystemExit(data)
    return data


def login(name):
    user = {'username': name, 'password': PASSWORD}
    return check('login ' + name, call(8001, '/api/users/login/', user), 200)['access']


def register(role):
    name = f'{role}{stamp}'
    user = {'username': name, 'email': name + '@example.com', 'password': PASSWORD, 'role': role}
    check('register ' + role, call(8001, '/api/users/register/', user), 201)
    return login(name)


organizer = register('organizer')
attendee = register('attendee')

# people can't register as gate staff, so create one inside the container
staff_name = f'gate{stamp}'
code = ("from accounts.models import User; "
        f"User.objects.create_user('{staff_name}', '{staff_name}@example.com', "
        f"'{PASSWORD}', role='gate_staff')")
subprocess.run(['docker', 'compose', 'exec', '-T', 'user-service',
                'python', 'manage.py', 'shell', '-c', code], check=True)
staff = login(staff_name)

event = check('create event', call(8002, '/api/events/', {
    'title': 'Demo event', 'location': 'Main hall', 'status': 'published',
    'start_date': '2027-02-01T10:00:00Z', 'end_date': '2027-02-01T12:00:00Z'}, organizer), 201)
ticket_type = check('add ticket type', call(8002, f"/api/events/{event['id']}/ticket-types/", {
    'name': 'Regular', 'price': '100.00', 'available_quantity': 2}, organizer), 201)


def buy(quantity, simulate='success'):
    return call(8003, '/api/tickets/purchase/', {
        'event_id': event['id'], 'ticket_type_id': ticket_type['id'],
        'quantity': quantity, 'simulate': simulate}, attendee)


check('declined payment', buy(1, 'failure'), 402)
order = check('buy 2 tickets', buy(2), 201)['data']
check('sold out', buy(1), 409)
check('my tickets', call(8003, '/api/tickets/my/', token=attendee), 200)
scan = {'qr_token': order['tickets'][0]['qr_token']}
check('first scan', call(8005, '/api/checkin/scan/', scan, staff), 200)
check('second scan rejected', call(8005, '/api/checkin/scan/', scan, staff), 409)
report = check('report', call(8006, f"/api/reports/summary/?event_id={event['id']}",
                              token=organizer), 200)['data']
print('Sold', report['tickets_sold'], '| revenue', report['total_revenue'],
      '| attended', report['attendance'])
print('The full demo flow works.')
