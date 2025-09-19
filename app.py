from flask import Flask, request, jsonify, session, redirect, url_for, render_template, flash, send_from_directory, make_response
from flask_cors import CORS
from functools import wraps
import json
import os
import uuid
import random
import string
from datetime import datetime
from wakepy import keep
from werkzeug.utils import secure_filename

with keep.running():
    print("SYSTEM WILL NOT SLEEP")

# Initialize Flask app
app = Flask(__name__, static_folder="static", template_folder="templates")
CORS(app)

# Configuration
app.secret_key = os.environ.get('SECRET_KEY') or 'dev-secret-key-here'
app.config['DATA_FOLDER'] = os.path.join(os.path.dirname(__file__), 'data')
os.makedirs(app.config['DATA_FOLDER'], exist_ok=True)

# Ticket system configuration
app.config['UPLOAD_FOLDER'] = os.path.join(app.config['DATA_FOLDER'], 'uploads')
app.config['MAX_CONTENT_LENGTH'] = 16 * 1024 * 1024  # 16MB max file size
ALLOWED_EXTENSIONS = {'png', 'jpg', 'jpeg', 'gif'}

# Generate ID functions
def generate_short_id(length=5):
    """Generate a short alphanumeric ID"""
    characters = string.ascii_uppercase + string.digits
    return ''.join(random.choice(characters) for _ in range(length))

def generate_unique_ticket_id():
    """Generate a unique ticket ID that doesn't exist in open or resolved tickets"""
    tickets = read_json(TICKETS_FILE)
    resolved_tickets = read_json(RESOLVED_TICKETS_FILE)
    all_existing_ids = {t['id'] for t in tickets + resolved_tickets}
    
    while True:
        new_id = generate_short_id()
        if new_id not in all_existing_ids:
            return new_id

# Create upload folder if it doesn't exist
os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)

# User authentication
USERS = {
    "Admin": "Password"
}

# File paths
INVENTORY_FILE = os.path.join(app.config['DATA_FOLDER'], 'inventory.json')
REMOVALS_FILE = os.path.join(app.config['DATA_FOLDER'], 'removals.json')
ACTIVITY_FILE = os.path.join(app.config['DATA_FOLDER'], 'activity.json')
TICKETS_FILE = os.path.join(app.config['DATA_FOLDER'], 'tickets.json')
RESOLVED_TICKETS_FILE = os.path.join(app.config['DATA_FOLDER'], 'resolved_tickets.json')

# Store data for tickets
stores = [
    {"id": "2743", "name": "Nampa"},
    {"id": "13903", "name": "12th"},
    {"id": "32649", "name": "Midland"},
    {"id": "5582", "name": "Caldwell"},
    {"id": "38663", "name": "10th"},
    {"id": "11887", "name": "Meridian"},
    {"id": "4952", "name": "Overland"},
    {"id": "23720", "name": "I-84"},
    {"id": "16113", "name": "Locust"},
    {"id": "31936", "name": "Cherry"},
    {"id": "13630", "name": "Franklin"},
    {"id": "23754", "name": "Mitchel"},
    {"id": "3568", "name": "Westgate"},
    {"id": "7873", "name": "Glenwood"},
    {"id": "32394", "name": "Ustick"},
    {"id": "249", "name": "Orchard"},
    {"id": "22567", "name": "Downtown"},
    {"id": "10172", "name": "Broadway"},
    {"id": "4289", "name": "Vista"},
    {"id": "29012", "name": "Columbia Village"},
    {"id": "19731", "name": "Eagle"},
    {"id": "33785", "name": "Linder"},
    {"id": "15034", "name": "Emmett"},
    {"id": "39880", "name": "Star"},
    {"id": "26301", "name": "Garrity"},
    {"id": "43339", "name": "Amity"},
    {"id": "39558", "name": "Five mile"},
    {"id": "36682", "name": "Kuna"}
]

def initialize_data_files():
    """Create data files if they don't exist with initial data"""
    defaults = {
        INVENTORY_FILE: [
            {
                "id": str(uuid.uuid4()),
                "name": "iPhone 13",
                "quantity": 8,
                "category": "Phones",
                "threshold": 5,
                "upc": "123456789012",
                "model": "A2487"
            },
            {
                "id": str(uuid.uuid4()),
                "name": "MacBook Pro",
                "quantity": 3,
                "category": "Laptops",
                "threshold": 5,
                "upc": "987654321098",
                "model": "M1 Pro"
            }
        ],
        REMOVALS_FILE: [],
        ACTIVITY_FILE: [],
        TICKETS_FILE: [],
        RESOLVED_TICKETS_FILE: []
    }
    
    for file_path, default_data in defaults.items():
        if not os.path.exists(file_path):
            with open(file_path, 'w') as f:
                json.dump(default_data, f, indent=2)

initialize_data_files()

def read_json(file_path):
    """Read JSON data from file"""
    try:
        with open(file_path, 'r') as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return []

def write_json(file_path, data):
    """Write data to JSON file"""
    with open(file_path, 'w') as f:
        json.dump(data, f, indent=2)

def log_activity(action):
    """Record user activities with timestamp"""
    if 'username' not in session:
        return
        
    activity = {
        "user": session['username'],
        "action": action,
        "timestamp": datetime.now().isoformat()
    }
    activities = read_json(ACTIVITY_FILE)
    activities.append(activity)
    write_json(ACTIVITY_FILE, activities)

def allowed_file(filename):
    return '.' in filename and \
           filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

def delete_ticket_photos(photo_filenames):
    """Delete photo files associated with a ticket"""
    for filename in photo_filenames:
        file_path = os.path.join(app.config['UPLOAD_FOLDER'], filename)
        try:
            if os.path.exists(file_path):
                os.remove(file_path)
        except Exception as e:
            print(f"Error deleting file {filename}: {str(e)}")

# Authentication decorator
def login_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'username' not in session:
            flash('Please log in to access this page', 'warning')
            return redirect(url_for('login'))
        return f(*args, **kwargs)
    return decorated_function

# ======================
# AUTHENTICATION ROUTES
# ======================

@app.route('/api/checklist/reset', methods=['POST'])
@login_required
def reset_checklist():
    reset_users = ["Admin", "rnihart"]  
    if session['username'].lower() not in [u.lower() for u in reset_users]:
        return jsonify({"success": False, "message": "Not authorized"}), 403
    
    try:
        # Reset checklist data
        default_data = {}
        write_json(CHECKLIST_FILE, default_data)
        log_activity(f"Checklist reset by {session['username']}")
        return jsonify({"success": True, "message": "Checklist reset successfully"})
    except Exception as e:
        return jsonify({"success": False, "message": f"Error resetting checklist: {str(e)}"}), 500
    
@app.route('/api/user-can-reset')
@login_required
def user_can_reset():
    reset_users = ["Admin", "rnihart"]
    can_reset = session['username'].lower() in [u.lower() for u in reset_users]
    return jsonify({"canReset": can_reset})

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form.get('username')
        password = request.form.get('password')
        
        if username in USERS and USERS[username] == password:
            session['username'] = username
            log_activity(f"User {username} logged in")
            flash('Login successful!', 'success')
            return redirect(url_for('index'))
        
        flash('Invalid username or password', 'danger')
    
    return render_template('login.html')

@app.route('/logout')
def logout():
    if 'username' in session:
        log_activity(f"User {session['username']} logged out")
        session.pop('username', None)
    flash('You have been logged out', 'info')
    return redirect(url_for('login'))

# ======================
# MAIN APPLICATION ROUTES
# ======================

@app.route('/low-stock')
@login_required
def low_stock():
    inventory = read_json(INVENTORY_FILE)
    low_stock_items = [item for item in inventory if item['quantity'] < item.get('threshold', 5)]
    return render_template('low_stock.html', low_stock_items=low_stock_items)

@app.route('/api/low-stock', methods=['GET'])
@login_required
def get_low_stock():
    try:
        inventory = read_json(INVENTORY_FILE)
        low_stock_items = [item for item in inventory if item['quantity'] < item.get('threshold', 5)]
        return jsonify(low_stock_items)
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@app.route('/')
@login_required
def index():
    try:
        inventory = read_json(INVENTORY_FILE)
        removals = read_json(REMOVALS_FILE)
        activities = read_json(ACTIVITY_FILE)
        tickets = read_json(TICKETS_FILE)
        
        stats = {
            "total_items": sum(item['quantity'] for item in inventory),
            "low_stock": sum(1 for item in inventory if item['quantity'] < item.get('threshold', 5)),
            "total_products": len(inventory),
            "total_removals": len(removals),
            "open_tickets": len(tickets),
            "recent_activity": activities[-5:] if len(activities) > 5 else activities
        }
        
        return render_template('index.html', stats=stats)
    except Exception as e:
        flash(f'Error loading dashboard: {str(e)}', 'danger')
        return render_template('index.html', stats={})

@app.route('/inventory')
@login_required
def inventory():
    inventory_data = read_json(INVENTORY_FILE)
    return render_template('inventory.html', inventory=inventory_data)

@app.route('/add-item', methods=['GET', 'POST'])
@login_required
def add_item():
    if request.method == 'POST':
        try:
            # Get data from JSON if content-type is application/json
            if request.is_json:
                data = request.get_json()
                new_item = {
                    "id": str(uuid.uuid4()),
                    "name": data.get('name'),
                    "upc": data.get('upc'),
                    "model": data.get('model', ''),  # Make model optional
                    "quantity": int(data.get('quantity', 0)),
                    "threshold": int(data.get('threshold', 5)),
                    "category": data.get('category', 'Uncategorized'),
                    "timestamp": datetime.now().isoformat()
                }
            else:  # Fallback to form data
                new_item = {
                    "id": str(uuid.uuid4()),
                    "name": request.form.get('name'),
                    "upc": request.form.get('upc'),
                    "model": request.form.get('model', ''),
                    "quantity": int(request.form.get('quantity', 0)),
                    "threshold": int(request.form.get('threshold', 5)),
                    "category": request.form.get('category', 'Uncategorized'),
                    "timestamp": datetime.now().isoformat()
                }
            
            # Validate required fields (only name and upc now)
            if not new_item['name'] or not new_item['upc']:
                return jsonify({"success": False, "message": "Name and UPC are required"}), 400
            
            inventory = read_json(INVENTORY_FILE)
            
            # Check if UPC already exists
            if any(item['upc'] == new_item['upc'] for item in inventory):
                return jsonify({"success": False, "message": "Item with this UPC already exists"}), 400
            
            inventory.append(new_item)
            write_json(INVENTORY_FILE, inventory)
            
            log_activity(f"Added item: {new_item['name']} (ID: {new_item['id']})")
            return jsonify({
                "success": True,
                "message": "Item added successfully",
                "item": new_item
            })
            
        except ValueError as e:
            return jsonify({"success": False, "message": f"Invalid number value: {str(e)}"}), 400
        except Exception as e:
            return jsonify({"success": False, "message": f"Error adding item: {str(e)}"}), 500
    
    return render_template('add_item.html')

@app.route('/removals')
@login_required
def removals():
    removals_data = read_json(REMOVALS_FILE)
    inventory_data = read_json(INVENTORY_FILE)
    
    # Create a mapping of item_id to item details for quick lookup
    item_map = {item['id']: item for item in inventory_data}
    
    # Enhance removal data with item details
    enhanced_removals = []
    for removal in removals_data:
        item = item_map.get(removal['item_id'], {})
        enhanced_removal = removal.copy()
        enhanced_removal['item_details'] = item
        enhanced_removals.append(enhanced_removal)
    
    return render_template('removals.html', removals=enhanced_removals)

@app.route('/activity-log')
@login_required
def activity_log():
    activities = read_json(ACTIVITY_FILE)
    return render_template('activity_log.html', activities=activities)

#=======================
#    CHECK LIST     
#=======================

CHECKLIST_FILE = os.path.join(app.config['DATA_FOLDER'], 'checklist.json')

# Initialize checklist file if it doesn't exist
def initialize_checklist_file():
    if not os.path.exists(CHECKLIST_FILE):
        default_data = {}
        with open(CHECKLIST_FILE, 'w') as f:
            json.dump(default_data, f, indent=2)

initialize_checklist_file()

@app.route('/checklist')
@login_required
def checklist():
    return render_template('checklist.html')

@app.route('/api/checklist', methods=['GET'])
@login_required
def get_checklist():
    try:
        return jsonify(read_json(CHECKLIST_FILE))
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@app.route('/api/checklist', methods=['POST'])
@login_required
def update_checklist():
    try:
        data = request.get_json()
        write_json(CHECKLIST_FILE, data)
        return jsonify({"success": True})
    except Exception as e:
        return jsonify({"error": str(e)}), 500

# ======================
#  MOBILE APP
#=======================
@app.route('/manifest.json')
def manifest():
    return send_from_directory('static', 'manifest.json')

@app.route('/service-worker.js')
def service_worker():
    response = make_response(send_from_directory('static', 'service-worker.js'))
    response.headers['Cache-Control'] = 'no-cache'
    return response


# ======================
# API ENDPOINTS
# ======================

@app.route('/api/stats')
@login_required
def get_stats():
    try:
        inventory = read_json(INVENTORY_FILE)
        removals = read_json(REMOVALS_FILE)
        activities = read_json(ACTIVITY_FILE)
        tickets = read_json(TICKETS_FILE)
        
        stats = {
            "total_items": sum(item['quantity'] for item in inventory),
            "low_stock": sum(1 for item in inventory if item['quantity'] < item.get('threshold', 5)),
            "total_products": len(inventory),
            "total_removals": len(removals),
            "open_tickets": len(tickets),
            "recent_activity": activities[-5:] if len(activities) > 5 else activities
        }
        return jsonify(stats)
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@app.route('/api/inventory', methods=['GET'])
@login_required
def get_inventory():
    try:
        return jsonify(read_json(INVENTORY_FILE))
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@app.route('/api/increase-quantity', methods=['POST'])
@login_required
def increase_quantity():
    try:
        data = request.get_json()
        if not data:
            return jsonify({"success": False, "message": "No data provided"}), 400

        # Validate required fields
        required_fields = ['itemId', 'amount']
        if not all(field in data for field in required_fields):
            return jsonify({"success": False, "message": "Missing required fields"}), 400

        item_id = data['itemId']
        amount = int(data['amount'])

        if amount <= 0:
            return jsonify({"success": False, "message": "Amount must be positive"}), 400

        # Update inventory
        inventory = read_json(INVENTORY_FILE)
        item = next((item for item in inventory if item['id'] == item_id), None)
        
        if not item:
            return jsonify({"success": False, "message": "Item not found"}), 404
            
        item['quantity'] += amount
        write_json(INVENTORY_FILE, inventory)
        
        # Log activity
        log_activity(f"Increased quantity: {amount}x {item['name']} (now {item['quantity']})")
        
        return jsonify({
            "success": True,
            "message": "Quantity increased successfully",
            "newQuantity": item['quantity']
        })

    except ValueError:
        return jsonify({"success": False, "message": "Invalid amount value"}), 400
    except Exception as e:
        app.logger.error(f"Error increasing quantity: {str(e)}")
        return jsonify({"success": False, "message": f"Server error: {str(e)}"}), 500

@app.route('/api/record-removal', methods=['POST'])
@login_required
def record_removal():
    try:
        data = request.get_json()
        if not data:
            return jsonify({"success": False, "message": "No data provided"}), 400

        # Validate required fields
        required_fields = ['itemId', 'amount', 'employee', 'purpose']
        if not all(field in data for field in required_fields):
            return jsonify({"success": False, "message": "Missing required fields"}), 400

        item_id = data['itemId']
        amount = int(data['amount'])
        employee = data['employee']
        purpose = data['purpose']
        store = data.get('store', 'Not specified')

        if amount <= 0:
            return jsonify({"success": False, "message": "Amount must be positive"}), 400

        # Update inventory
        inventory = read_json(INVENTORY_FILE)
        item = next((item for item in inventory if item['id'] == item_id), None)
        
        if not item:
            return jsonify({"success": False, "message": "Item not found"}), 404
            
        if item['quantity'] < amount:
            return jsonify({"success": False, "message": "Insufficient quantity"}), 400
            
        item['quantity'] -= amount
        write_json(INVENTORY_FILE, inventory)
        
        # Record removal
        removal = {
            "id": str(uuid.uuid4()),
            "item_id": item_id,
            "item_name": item['name'],
            "amount": amount,
            "remaining": item['quantity'],
            "employee": employee,
            "purpose": purpose,
            "store": store,
            "timestamp": datetime.now().isoformat(),
            "processed_by": session['username']
        }
        
        removals = read_json(REMOVALS_FILE)
        removals.append(removal)
        write_json(REMOVALS_FILE, removals)
        
        log_activity(f"Recorded removal: {amount}x {item['name']} by {employee}")
        return jsonify({
            "success": True,
            "message": "Removal recorded successfully",
            "remaining": item['quantity']
        })

    except ValueError:
        return jsonify({"success": False, "message": "Invalid amount value"}), 400
    except Exception as e:
        app.logger.error(f"Error recording removal: {str(e)}")
        return jsonify({"success": False, "message": f"Server error: {str(e)}"}), 500       

@app.route('/api/removal-history', methods=['GET'])
@login_required
def get_removal_history():
    try:
        removals = read_json(REMOVALS_FILE)
        return jsonify(removals)
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@app.route('/api/removals', methods=['GET'])
@login_required
def get_removals():
    try:
        removals_data = read_json(REMOVALS_FILE)
        inventory_data = read_json(INVENTORY_FILE)
        
        # Create a mapping of item_id to item details for quick lookup
        item_map = {item['id']: item for item in inventory_data}
        
        # Enhance removal data with item details
        enhanced_removals = []
        for removal in removals_data:
            item = item_map.get(removal['item_id'], {})
            enhanced_removal = removal.copy()
            enhanced_removal['item_details'] = item
            enhanced_removals.append(enhanced_removal)
            
        return jsonify(enhanced_removals)
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@app.route('/api/activity', methods=['GET'])
@login_required
def get_activity():
    try:
        return jsonify(read_json(ACTIVITY_FILE))
    except Exception as e:
        return jsonify({"error": str(e)}), 500

# ======================
# GROUPS
# ======================

STORE_DATA = [
    # Group 1
    [
        {"nsn": 2743, "name": "Nampa", "address": "148 Caldwell Blvd, Nampa, Idaho"},
        {"nsn": 13903, "name": "12th", "address": "1108 12th Avenue Road, Nampa, Idaho"},
        {"nsn": 32649, "name": "Midland", "address": "16801 N Marketplace Blvd, Nampa, Idaho"},
        {"nsn": 5582, "name": "Caldwell", "address": "2923 E Cleveland Blvd, Caldwell, Idaho"},
        {"nsn": 38663, "name": "10th", "address": "612 10th Avenue Rd, Caldwell, Idaho"}
    ],
    # Group 2
    [
        {"nsn": 11887, "name": "Meridian", "address": "195 E. Central Drive Meridian, Idaho"},
        {"nsn": 4952, "name": "Overland", "address": "7222 Overland Rdd, Boise, Idaho"},
        {"nsn": 23720, "name": "I-84", "address": "3100 E Magic View Dr, Meridian, Idaho"},
        {"nsn": 16113, "name": "Locust", "address": "1710 E. Fairview Ave, Meridian, Idaho"},
        {"nsn": 31936, "name": "Cherry", "address": "3415 W Cherry Lane, Meridian, Idaho"}
    ],
    # Group 3
    [
        {"nsn": 13630, "name": "Franklin", "address": "8571 W Franklin Rd, Boise, Idaho"},
        {"nsn": 23754, "name": "Mitchel", "address": "9804 Fairview Ave, Boise, Idaho"},
        {"nsn": 3568, "name": "Westgate", "address": "7811 Fairview Ave, Boise, Idaho"},
        {"nsn": 7873, "name": "Glenwood", "address": "4825 Glenwood, Boise, Idaho"},
        {"nsn": 32394, "name": "Ustick", "address": "3251 E Ustick Rd, Meridian, Idaho"}
    ],
    # Group 4
    [
        {"nsn": 249, "name": "Orchard", "address": "510 N Orchard, Boise, Idaho"},
        {"nsn": 22567, "name": "Downtown", "address": "2510 Fairview Ave, Boise, Idaho"},
        {"nsn": 10172, "name": "Broadway", "address": "1375 Broadway Ave, Boise, Idaho"},
        {"nsn": 4289, "name": "Vista", "address": "1185 Vista Ave, Boise, Idaho"},
        {"nsn": 29012, "name": "Columbia Village", "address": "6574 S Federal Way, Boise, Idaho"}
    ],
    # Group 5
    [
        {"nsn": 19731, "name": "Eagle", "address": "178 S Eagle Rd, Eagle, Idaho"},
        {"nsn": 33785, "name": "Linder", "address": "1460 WW Chinden Blvd, Meridian, Idaho"},
        {"nsn": 15034, "name": "Emmett", "address": "1335 S Washington Ave, Emmett, Idaho"},
        {"nsn": 39880, "name": "Star", "address": "10474 W State St, Star, Idaho"}
    ],
    # Group 6
    [
        {"nsn": 26301, "name": "Garrity", "address": "4412 Garrity Blvd, Nampa, Idaho"},
        {"nsn": 43339, "name": "Amity", "address": "3058 E Amirty Rd, Meridian, Idaho"},
        {"nsn": 39558, "name": "Five mile", "address": "6190 S FIve Mile Rd, Boise, Idaho"},
        {"nsn": 36682, "name": "Kuna", "address": "1311 N Meridian Road, Kuna, Idaho"}
    ]
]

@app.route('/store-groups')
@login_required
def store_groups():
    return render_template('store_group.html', groups=STORE_DATA)

# ======================
# TICKET SYSTEM ROUTES
# ======================

@app.route('/create_ticket')
@login_required
def create_ticket():
    return render_template('create_ticket.html')

@app.route('/view_tickets')
@login_required
def view_tickets():
    return render_template('view_tickets.html')

@app.route('/api/stores')
@login_required
def api_stores():
    return jsonify(stores)

@app.route('/api/tickets', methods=['GET', 'POST'])
@login_required
def api_tickets():
    if request.method == 'GET':
        store_id = request.args.get('store', 'all')
        tickets = read_json(TICKETS_FILE)
        
        if store_id == 'all':
            return jsonify(tickets)
        else:
            filtered_tickets = [t for t in tickets if t['store'] == store_id]
            return jsonify(filtered_tickets)
    
    elif request.method == 'POST':
        try:
            store = request.form['store']
            description = request.form['description']
            
            # Find store name
            store_name = next((s['name'] for s in stores if s['id'] == store), 'Unknown Store')
            
            # Handle file uploads
            photo_files = request.files.getlist('photos')
            photo_filenames = []
            
            for file in photo_files:
                if file and allowed_file(file.filename):
                    filename = secure_filename(file.filename)
                    # Add timestamp to make filename unique
                    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
                    unique_filename = f"{timestamp}_{filename}"
                    file.save(os.path.join(app.config['UPLOAD_FOLDER'], unique_filename))
                    photo_filenames.append(unique_filename)
            
            # Create ticket with unique ID
            ticket = {
                'id': generate_unique_ticket_id(),
                'store': store,
                'store_name': store_name,
                'description': description,
                'photos': photo_filenames,
                'created_by': session['username'],
                'created_at': datetime.now().isoformat(),
                'status': 'Open'
            }
            
            tickets = read_json(TICKETS_FILE)
            tickets.append(ticket)
            write_json(TICKETS_FILE, tickets)
            
            log_activity(f"Created ticket for store {store_name}: {description[:50]}...")
            
            return jsonify({'success': True, 'ticket_id': ticket['id']})
        
        except Exception as e:
            return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/api/tickets/<ticket_id>/resolve', methods=['POST'])
@login_required
def resolve_ticket(ticket_id):
    try:
        tickets = read_json(TICKETS_FILE)
        resolved_tickets = read_json(RESOLVED_TICKETS_FILE)
        
        # Find the ticket
        ticket = next((t for t in tickets if t['id'] == ticket_id), None)
        if not ticket:
            return jsonify({'success': False, 'error': 'Ticket not found'}), 404
        
        # Add resolution info
        ticket['resolved_by'] = session['username']
        ticket['resolved_at'] = datetime.now().isoformat()
        ticket['status'] = 'Resolved'
        
        # Move to resolved tickets
        resolved_tickets.append(ticket)
        write_json(RESOLVED_TICKETS_FILE, resolved_tickets)
        
        # Remove from active tickets
        tickets = [t for t in tickets if t['id'] != ticket_id]
        write_json(TICKETS_FILE, tickets)
        
        # Delete associated photos
        delete_ticket_photos(ticket['photos'])
        
        # Log activity
        log_activity(f"Resolved ticket for store {ticket['store_name']}: {ticket['description'][:50]}...")
        
        return jsonify({'success': True, 'message': 'Ticket resolved successfully'})
    
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/api/resolved-tickets', methods=['GET'])
@login_required
def get_resolved_tickets():
    try:
        store_id = request.args.get('store', 'all')
        resolved_tickets = read_json(RESOLVED_TICKETS_FILE)
        
        if store_id == 'all':
            return jsonify(resolved_tickets)
        else:
            filtered_tickets = [t for t in resolved_tickets if t['store'] == store_id]
            return jsonify(filtered_tickets)
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@app.route('/uploads/<filename>')
@login_required
def uploaded_file(filename):
    return send_from_directory(app.config['UPLOAD_FOLDER'], filename)

# ======================
# RUN APPLICATION
# ======================
if __name__ == '__main__':
    port = int(os.environ.get('PORT', 20739))
    app.run(host='0.0.0.0', port=port, debug=True)