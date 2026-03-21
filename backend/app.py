"""
LUNE - Premium Billing Application
Backend API using Flask, MongoDB, JWT, and Bcrypt
"""

import os
from datetime import datetime, timedelta
from functools import wraps
from bson.objectid import ObjectId
import jwt
import bcrypt
from flask import Flask, request, jsonify
from flask_cors import CORS
from pymongo import MongoClient
from pymongo.errors import DuplicateKeyError

# Initialize Flask app
app = Flask(__name__)

# Configuration
app.config['SECRET_KEY'] = os.environ.get('SECRET_KEY', 'your-secret-key-change-in-production')
app.config['MONGO_URI'] = os.environ.get('MONGO_URI', 'mongodb://localhost:27017/lune_db')
app.config['JWT_EXPIRATION_HOURS'] = 24

# Enable CORS for frontend connection
CORS(app, resources={r"/api/*": {"origins": "*"}})

# MongoDB Connection
try:
    mongo_client = MongoClient(app.config['MONGO_URI'])
    db = mongo_client['lune_db']
    users_collection = db['users']
    bills_collection = db['bills']
    
    # Create indexes for better performance
    users_collection.create_index('email', unique=True)
    bills_collection.create_index('invoiceNumber')
    bills_collection.create_index('user')  # Index for user-based filtering
    
    print("✓ Connected to MongoDB - lune_db")
except Exception as e:
    print(f"✗ MongoDB Connection Error: {e}")
    raise


# ========================================
# Helper Functions
# ========================================

def hash_password(password):
    """Hash password using bcrypt"""
    return bcrypt.hashpw(password.encode('utf-8'), bcrypt.gensalt()).decode('utf-8')


def check_password(password, hashed_password):
    """Verify password against hash"""
    return bcrypt.checkpw(password.encode('utf-8'), hashed_password.encode('utf-8'))


def generate_jwt_token(user_id, email):
    """Generate JWT token for user"""
    payload = {
        'user_id': str(user_id),
        'email': email,
        'exp': datetime.utcnow() + timedelta(hours=app.config['JWT_EXPIRATION_HOURS']),
        'iat': datetime.utcnow()
    }
    return jwt.encode(payload, app.config['SECRET_KEY'], algorithm='HS256')


def verify_jwt_token(token):
    """Verify and decode JWT token"""
    try:
        payload = jwt.decode(token, app.config['SECRET_KEY'], algorithms=['HS256'])
        return payload
    except jwt.ExpiredSignatureError:
        return None
    except jwt.InvalidTokenError:
        return None


def token_required(f):
    """
    Decorator to require valid JWT token from Authorization header
    Extracts user email from token payload and passes it to route handler
    """
    @wraps(f)
    def decorated(*args, **kwargs):
        token = request.headers.get('Authorization')
        
        if not token:
            return jsonify({'error': 'Missing authorization token'}), 401
        
        # Remove 'Bearer ' prefix if present
        if token.startswith('Bearer '):
            token = token[7:]
        
        payload = verify_jwt_token(token)
        if not payload:
            return jsonify({'error': 'Invalid or expired token'}), 401
        
        # payload contains 'user_id', 'email', 'exp', 'iat'
        return f(payload, *args, **kwargs)
    
    return decorated


def serialize_doc(doc):
    """Convert MongoDB document to JSON-serializable format"""
    if doc and '_id' in doc:
        doc['_id'] = str(doc['_id'])
    return doc


# ========================================
# Authentication Endpoints
# ========================================

@app.route('/api/signup', methods=['POST'])
def signup():
    """
    Register a new user
    Request body: {
        "email": "user@example.com",
        "password": "password123"
    }
    """
    try:
        data = request.get_json()
        
        if not data:
            return jsonify({'error': 'No data provided'}), 400
        
        email = data.get('email', '').strip().lower()
        password = data.get('password', '')
        
        # Validate input
        if not email or not password:
            return jsonify({'error': 'Email and password are required'}), 400
        
        if len(password) < 6:
            return jsonify({'error': 'Password must be at least 6 characters'}), 400
        
        if '@' not in email:
            return jsonify({'error': 'Invalid email format'}), 400
        
        # Check if user already exists
        existing_user = users_collection.find_one({'email': email})
        if existing_user:
            return jsonify({'error': 'User already exists'}), 409
        
        # Hash password and create user
        hashed_password = hash_password(password)
        user_data = {
            'email': email,
            'password': hashed_password,
            'created_at': datetime.utcnow()
        }
        
        result = users_collection.insert_one(user_data)
        
        # Generate JWT token
        token = generate_jwt_token(result.inserted_id, email)
        
        return jsonify({
            'message': 'User registered successfully',
            'token': token,
            'user': {
                'id': str(result.inserted_id),
                'email': email
            }
        }), 201
    
    except Exception as e:
        return jsonify({'error': f'Signup failed: {str(e)}'}), 500


@app.route('/api/login', methods=['POST'])
def login():
    """
    Login user and return JWT token
    Request body: {
        "email": "user@example.com",
        "password": "password123"
    }
    """
    try:
        data = request.get_json()
        
        if not data:
            return jsonify({'error': 'No data provided'}), 400
        
        email = data.get('email', '').strip().lower()
        password = data.get('password', '')
        
        # Validate input
        if not email or not password:
            return jsonify({'error': 'Email and password are required'}), 400
        
        # Find user
        user = users_collection.find_one({'email': email})
        
        if not user:
            return jsonify({'error': 'Invalid email or password'}), 401
        
        # Verify password
        if not check_password(password, user['password']):
            return jsonify({'error': 'Invalid email or password'}), 401
        
        # Generate JWT token
        token = generate_jwt_token(user['_id'], email)
        
        return jsonify({
            'message': 'Login successful',
            'token': token,
            'user': {
                'id': str(user['_id']),
                'email': email
            }
        }), 200
    
    except Exception as e:
        return jsonify({'error': f'Login failed: {str(e)}'}), 500


@app.route('/api/reset-password', methods=['POST'])
def reset_password():
    """
    Reset user password
    Request body: {
        "email": "user@example.com",
        "password": "newpassword123"
    }
    """
    try:
        data = request.get_json()
        
        if not data:
            return jsonify({'error': 'No data provided'}), 400
        
        email = data.get('email', '').strip().lower()
        password = data.get('password', '')
        
        # Validate input
        if not email or not password:
            return jsonify({'error': 'Email and password are required'}), 400
        
        if len(password) < 6:
            return jsonify({'error': 'Password must be at least 6 characters'}), 400
        
        if '@' not in email:
            return jsonify({'error': 'Invalid email format'}), 400
        
        # Find user by email
        user = users_collection.find_one({'email': email})
        
        if not user:
            return jsonify({'error': 'User not found'}), 404
        
        # Hash new password
        hashed_password = hash_password(password)
        
        # Update password in database
        users_collection.update_one(
            {'email': email},
            {'$set': {
                'password': hashed_password,
                'password_reset_at': datetime.utcnow()
            }}
        )
        
        return jsonify({
            'message': 'Password reset successfully',
            'email': email
        }), 200
    
    except Exception as e:
        return jsonify({'error': f'Password reset failed: {str(e)}'}), 500


# ========================================
# Bill Endpoints
# ========================================

@app.route('/api/bills', methods=['POST'])
@token_required
def create_bill(payload):
    """
    Create a new bill
    Request body: {
        "invoiceNumber": "INV-001",
        "company": "Company Name",
        "customer": "Customer Name",
        "items": [...],
        "total": 1000,
        ...
    }
    """
    try:
        data = request.get_json()
        
        if not data:
            return jsonify({'error': 'No data provided'}), 400
        
        # Add metadata
        bill_data = {
            **data,
            'user': payload['email'],
            'created_at': datetime.utcnow(),
            'updated_at': datetime.utcnow()
        }
        
        result = bills_collection.insert_one(bill_data)
        
        return jsonify({
            'message': 'Bill created successfully',
            'bill_id': str(result.inserted_id)
        }), 201
    
    except Exception as e:
        return jsonify({'error': f'Failed to create bill: {str(e)}'}), 500


@app.route('/api/bills', methods=['GET'])
@token_required
def get_bills(payload):
    """
    Get all bills for the authenticated user
    """
    try:
        user_email = payload['email']
        
        # Fetch bills for the current user
        bills = list(bills_collection.find({'user': user_email}).sort('created_at', -1))
        
        # Serialize documents
        bills = [serialize_doc(bill) for bill in bills]
        
        return jsonify({
            'bills': bills,
            'count': len(bills)
        }), 200
    
    except Exception as e:
        return jsonify({'error': f'Failed to fetch bills: {str(e)}'}), 500


@app.route('/api/bills/filter', methods=['GET'])
@token_required
def filter_bills(payload):
    """
    Filter bills by company and/or customer (case-insensitive)
    Query parameters:
    - company: string (optional)
    - customer: string (optional)
    
    Example: /api/bills/filter?company=Madras&customer=John
    """
    try:
        user_email = payload['email']
        company = request.args.get('company', '').strip()
        customer = request.args.get('customer', '').strip()
        
        # Build filter query
        filter_query = {'user': user_email}
        
        if company:
            # Case-insensitive regex search
            filter_query['company'] = {'$regex': company, '$options': 'i'}
        
        if customer:
            # Case-insensitive regex search
            filter_query['customer'] = {'$regex': customer, '$options': 'i'}
        
        # Fetch filtered bills
        bills = list(bills_collection.find(filter_query).sort('created_at', -1))
        
        # Serialize documents
        bills = [serialize_doc(bill) for bill in bills]
        
        return jsonify({
            'bills': bills,
            'count': len(bills),
            'filters': {
                'company': company if company else None,
                'customer': customer if customer else None
            }
        }), 200
    
    except Exception as e:
        return jsonify({'error': f'Failed to filter bills: {str(e)}'}), 500


@app.route('/api/bills/<bill_id>', methods=['GET'])
@token_required
def get_bill(payload, bill_id):
    """
    Get a specific bill by ID
    """
    try:
        user_email = payload['email']
        
        try:
            bill_obj_id = ObjectId(bill_id)
        except:
            return jsonify({'error': 'Invalid bill ID'}), 400
        
        bill = bills_collection.find_one({
            '_id': bill_obj_id,
            'user': user_email
        })
        
        if not bill:
            return jsonify({'error': 'Bill not found'}), 404
        
        bill = serialize_doc(bill)
        
        return jsonify({'bill': bill}), 200
    
    except Exception as e:
        return jsonify({'error': f'Failed to fetch bill: {str(e)}'}), 500


@app.route('/api/bills/<bill_id>', methods=['PUT'])
@token_required
def update_bill(payload, bill_id):
    """
    Update a bill
    """
    try:
        user_email = payload['email']
        data = request.get_json()
        
        if not data:
            return jsonify({'error': 'No data provided'}), 400
        
        try:
            bill_obj_id = ObjectId(bill_id)
        except:
            return jsonify({'error': 'Invalid bill ID'}), 400
        
        # Add updated timestamp
        data['updated_at'] = datetime.utcnow()
        
        result = bills_collection.update_one(
            {'_id': bill_obj_id, 'user': user_email},
            {'$set': data}
        )
        
        if result.matched_count == 0:
            return jsonify({'error': 'Bill not found'}), 404
        
        return jsonify({
            'message': 'Bill updated successfully',
            'bill_id': bill_id
        }), 200
    
    except Exception as e:
        return jsonify({'error': f'Failed to update bill: {str(e)}'}), 500


@app.route('/api/bills/<bill_id>', methods=['DELETE'])
@token_required
def delete_bill(payload, bill_id):
    """
    Delete a bill
    """
    try:
        user_email = payload['email']
        
        try:
            bill_obj_id = ObjectId(bill_id)
        except:
            return jsonify({'error': 'Invalid bill ID'}), 400
        
        result = bills_collection.delete_one({
            '_id': bill_obj_id,
            'user': user_email
        })
        
        if result.deleted_count == 0:
            return jsonify({'error': 'Bill not found'}), 404
        
        return jsonify({'message': 'Bill deleted successfully'}), 200
    
    except Exception as e:
        return jsonify({'error': f'Failed to delete bill: {str(e)}'}), 500


# ========================================
# Health Check Endpoint
# ========================================

@app.route('/api/health', methods=['GET'])
def health_check():
    """Health check endpoint"""
    return jsonify({
        'status': 'healthy',
        'service': 'LUNE Billing API',
        'timestamp': datetime.utcnow().isoformat()
    }), 200


# ========================================
# Error Handlers
# ========================================

@app.errorhandler(404)
def not_found(error):
    """Handle 404 errors"""
    return jsonify({'error': 'Endpoint not found'}), 404


@app.errorhandler(500)
def server_error(error):
    """Handle 500 errors"""
    return jsonify({'error': 'Internal server error'}), 500


# ========================================
# Root Endpoint
# ========================================

@app.route('/', methods=['GET'])
def root():
    """Root endpoint"""
    return jsonify({
        'service': 'LUNE Billing API',
        'version': '1.0.0',
        'status': 'running',
        'endpoints': {
            'auth': {
                'post_signup': '/api/signup',
                'post_login': '/api/login'
            },
            'bills': {
                'post_bill': '/api/bills',
                'get_bills': '/api/bills',
                'get_bill': '/api/bills/<bill_id>',
                'update_bill': '/api/bills/<bill_id>',
                'delete_bill': '/api/bills/<bill_id>',
                'filter_bills': '/api/bills/filter?company=&customer='
            },
            'health': '/api/health'
        }
    }), 200


# ========================================
# Main
# ========================================

if __name__ == '__main__':
    print("""
    ╔═════════════════════════════════════╗
    ║  LUNE - Premium Billing API         ║
    ║  Running on http://localhost:5000   ║
    ╚═════════════════════════════════════╝
    """)
    
    app.run(
        host='0.0.0.0',
        port=5000,
        debug=True,
        use_reloader=False
    )
