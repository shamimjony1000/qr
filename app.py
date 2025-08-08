# Dynamic QR Code Generator with Admin Dashboard
# Complete Flask Application

import os
import uuid
import sqlite3
from datetime import datetime
from PIL import Image, ImageDraw
import qrcode
# Simplified imports for qrcode 8.2 compatibility
from flask import Flask, render_template, request, redirect, url_for, send_file, flash, session, jsonify
from werkzeug.utils import secure_filename
from werkzeug.security import generate_password_hash, check_password_hash
import io
import base64

app = Flask(__name__)
app.secret_key = 'your-secret-key-change-this-in-production'
app.config['UPLOAD_FOLDER'] = 'static/uploads'
app.config['QR_FOLDER'] = 'static/qr_codes'

# Ensure directories exist
os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)
os.makedirs(app.config['QR_FOLDER'], exist_ok=True)
os.makedirs('templates', exist_ok=True)
os.makedirs('static/css', exist_ok=True)

# Predefined gradient color schemes (20 variations)
GRADIENT_COLORS = {
    'ocean': {'center': '#0077be', 'edge': '#00a8cc'},
    'sunset': {'center': '#ff6b35', 'edge': '#f7931e'},
    'forest': {'center': '#2d5016', 'edge': '#61892f'},
    'royal': {'center': '#4b0082', 'edge': '#8a2be2'},
    'fire': {'center': '#dc143c', 'edge': '#ff4500'},
    'sky': {'center': '#87ceeb', 'edge': '#4682b4'},
    'emerald': {'center': '#50c878', 'edge': '#00ff7f'},
    'gold': {'center': '#ffd700', 'edge': '#ffb347'},
    'midnight': {'center': '#191970', 'edge': '#483d8b'},
    'coral': {'center': '#ff7f50', 'edge': '#ff6347'},
    'lavender': {'center': '#e6e6fa', 'edge': '#dda0dd'},
    'mint': {'center': '#98fb98', 'edge': '#00fa9a'},
    'rose': {'center': '#ff69b4', 'edge': '#ff1493'},
    'amber': {'center': '#ffbf00', 'edge': '#ff8c00'},
    'teal': {'center': '#008080', 'edge': '#20b2aa'},
    'crimson': {'center': '#dc143c', 'edge': '#b22222'},
    'azure': {'center': '#f0ffff', 'edge': '#00bfff'},
    'violet': {'center': '#8b00ff', 'edge': '#9400d3'},
    'copper': {'center': '#b87333', 'edge': '#cd853f'},
    'sage': {'center': '#9caf88', 'edge': '#87a96b'}
}

def create_sample_qr_codes():
    """Create sample QR codes for all gradient colors if they don't exist"""
    conn = sqlite3.connect('qr_codes.db')
    c = conn.cursor()
    
    for gradient_name in GRADIENT_COLORS.keys():
        sample_id = f"sample_{gradient_name}"
        
        # Check if sample already exists
        c.execute('SELECT id FROM qr_codes WHERE id = ?', (sample_id,))
        if c.fetchone():
            continue  # Sample already exists
        
        # Create sample QR code
        sample_url = f"https://example.com/sample/{gradient_name}"
        short_url = f"http://localhost:5000/qr/{sample_id}"
        
        # Generate QR code image
        qr_img = create_qr_code_with_logo(short_url, gradient_name)
        
        # Save QR code image
        qr_filename = f"{sample_id}.png"
        qr_path = os.path.join(app.config['QR_FOLDER'], qr_filename)
        qr_img.save(qr_path)
        
        # Save to database
        c.execute('''INSERT INTO qr_codes (id, destination_url, gradient_color, logo_path)
                     VALUES (?, ?, ?, ?)''', (sample_id, sample_url, gradient_name, None))
    
    conn.commit()
    conn.close()

# Database initialization
def init_db():
    conn = sqlite3.connect('qr_codes.db')
    c = conn.cursor()
    
    # Create QR codes table
    c.execute('''CREATE TABLE IF NOT EXISTS qr_codes
                 (id TEXT PRIMARY KEY,
                  destination_url TEXT NOT NULL,
                  gradient_color TEXT NOT NULL,
                  logo_path TEXT,
                  scan_count INTEGER DEFAULT 0,
                  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)''')
    
    # Create admin users table
    c.execute('''CREATE TABLE IF NOT EXISTS admin_users
                 (id INTEGER PRIMARY KEY AUTOINCREMENT,
                  username TEXT UNIQUE NOT NULL,
                  password_hash TEXT NOT NULL)''')
    
    # Create default admin user (username: admin, password: admin123)
    admin_hash = generate_password_hash('admin123')
    c.execute('INSERT OR IGNORE INTO admin_users (username, password_hash) VALUES (?, ?)',
              ('admin', admin_hash))
    
    conn.commit()
    conn.close()

def create_qr_code_with_logo(data, gradient_name, logo_path=None):
    """Generate QR code with colors and optional logo"""
    
    # Create QR code instance
    qr = qrcode.QRCode(
        version=1,
        error_correction=qrcode.constants.ERROR_CORRECT_H,  # High error correction for logo
        box_size=10,
        border=4,
    )
    qr.add_data(data)
    qr.make(fit=True)
    
    # Get gradient colors (use center color for fill)
    colors = GRADIENT_COLORS.get(gradient_name, GRADIENT_COLORS['ocean'])
    
    # Generate QR code image with basic styling
    img = qr.make_image(fill_color=colors['center'], back_color='white')
    
    # Add logo if provided
    if logo_path and os.path.exists(logo_path):
        logo = Image.open(logo_path)
        
        # Calculate logo size (10% of QR code size)
        qr_width, qr_height = img.size
        logo_size = min(qr_width, qr_height) // 5
        
        # Resize logo
        logo = logo.resize((logo_size, logo_size), Image.Resampling.LANCZOS)
        
        # Create a white background for the logo
        logo_bg = Image.new('RGB', (logo_size + 20, logo_size + 20), 'white')
        logo_bg.paste(logo, (10, 10))
        
        # Calculate position to center logo
        logo_pos = ((qr_width - logo_bg.width) // 2, (qr_height - logo_bg.height) // 2)
        
        # Paste logo onto QR code
        img.paste(logo_bg, logo_pos)
    
    return img

@app.route('/')
def index():
    return render_template('index.html', gradients=GRADIENT_COLORS)

@app.route('/generate', methods=['POST'])
def generate_qr():
    destination_url = request.form.get('destination_url')
    gradient_color = request.form.get('gradient_color', 'ocean')
    
    if not destination_url:
        flash('Please provide a destination URL', 'error')
        return redirect(url_for('index'))
    
    # Generate unique ID for QR code
    qr_id = str(uuid.uuid4())[:8]
    
    # Handle logo upload
    logo_path = None
    if 'logo' in request.files:
        logo_file = request.files['logo']
        if logo_file.filename != '':
            filename = secure_filename(f"{qr_id}_{logo_file.filename}")
            logo_path = os.path.join(app.config['UPLOAD_FOLDER'], filename)
            logo_file.save(logo_path)
    
    # Create short URL for QR code
    short_url = f"{request.host_url}qr/{qr_id}"
    
    # Generate QR code
    qr_img = create_qr_code_with_logo(short_url, gradient_color, logo_path)
    
    # Save QR code image
    qr_filename = f"{qr_id}.png"
    qr_path = os.path.join(app.config['QR_FOLDER'], qr_filename)
    qr_img.save(qr_path)
    
    # Save to database
    conn = sqlite3.connect('qr_codes.db')
    c = conn.cursor()
    c.execute('''INSERT INTO qr_codes (id, destination_url, gradient_color, logo_path)
                 VALUES (?, ?, ?, ?)''', (qr_id, destination_url, gradient_color, logo_path))
    conn.commit()
    conn.close()
    
    return render_template('result.html', qr_id=qr_id, qr_filename=qr_filename)

@app.route('/qr/<qr_id>')
def redirect_qr(qr_id):
    """Handle QR code redirection and increment scan count"""
    conn = sqlite3.connect('qr_codes.db')
    c = conn.cursor()
    c.execute('SELECT destination_url FROM qr_codes WHERE id = ?', (qr_id,))
    result = c.fetchone()
    
    if result:
        # Increment scan count
        c.execute('UPDATE qr_codes SET scan_count = scan_count + 1 WHERE id = ?', (qr_id,))
        conn.commit()
        conn.close()
        return redirect(result[0])
    else:
        conn.close()
        return "QR Code not found", 404

@app.route('/download/<qr_id>')
def download_qr(qr_id):
    """Download QR code image"""
    qr_path = os.path.join(app.config['QR_FOLDER'], f"{qr_id}.png")
    if os.path.exists(qr_path):
        return send_file(qr_path, as_attachment=True, download_name=f"qr_code_{qr_id}.png")
    return "File not found", 404

# Admin routes
@app.route('/admin/login', methods=['GET', 'POST'])
def admin_login():
    if request.method == 'POST':
        username = request.form.get('username')
        password = request.form.get('password')
        
        conn = sqlite3.connect('qr_codes.db')
        c = conn.cursor()
        c.execute('SELECT password_hash FROM admin_users WHERE username = ?', (username,))
        result = c.fetchone()
        conn.close()
        
        if result and check_password_hash(result[0], password):
            session['admin_logged_in'] = True
            return redirect(url_for('admin_dashboard'))
        else:
            flash('Invalid credentials', 'error')
    
    return render_template('admin_login.html')

@app.route('/admin/logout')
def admin_logout():
    session.pop('admin_logged_in', None)
    return redirect(url_for('index'))

@app.route('/admin')
def admin_dashboard():
    if not session.get('admin_logged_in'):
        return redirect(url_for('admin_login'))
    
    # Create sample QR codes for all gradients if they don't exist
    create_sample_qr_codes()
    
    conn = sqlite3.connect('qr_codes.db')
    c = conn.cursor()
    c.execute('''SELECT id, destination_url, gradient_color, logo_path, scan_count, created_at
                 FROM qr_codes ORDER BY created_at DESC''')
    qr_codes = c.fetchall()
    conn.close()
    
    return render_template('admin_dashboard.html', qr_codes=qr_codes, gradients=GRADIENT_COLORS)

@app.route('/admin/create', methods=['POST'])
def admin_create_qr():
    if not session.get('admin_logged_in'):
        return redirect(url_for('admin_login'))
    
    destination_url = request.form.get('destination_url')
    gradient_color = request.form.get('gradient_color', 'ocean')
    
    if not destination_url:
        flash('Please provide a destination URL', 'error')
        return redirect(url_for('admin_dashboard'))
    
    # Generate unique ID for QR code
    qr_id = str(uuid.uuid4())[:8]
    
    # Handle logo upload
    logo_path = None
    if 'logo' in request.files:
        logo_file = request.files['logo']
        if logo_file.filename != '':
            filename = secure_filename(f"{qr_id}_{logo_file.filename}")
            logo_path = os.path.join(app.config['UPLOAD_FOLDER'], filename)
            logo_file.save(logo_path)
    
    # Create short URL for QR code
    short_url = f"{request.host_url}qr/{qr_id}"
    
    # Generate QR code
    qr_img = create_qr_code_with_logo(short_url, gradient_color, logo_path)
    
    # Save QR code image
    qr_filename = f"{qr_id}.png"
    qr_path = os.path.join(app.config['QR_FOLDER'], qr_filename)
    qr_img.save(qr_path)
    
    # Save to database
    conn = sqlite3.connect('qr_codes.db')
    c = conn.cursor()
    c.execute('''INSERT INTO qr_codes (id, destination_url, gradient_color, logo_path)
                 VALUES (?, ?, ?, ?)''', (qr_id, destination_url, gradient_color, logo_path))
    conn.commit()
    conn.close()
    
    flash('QR Code created successfully!', 'success')
    return redirect(url_for('admin_dashboard'))

@app.route('/admin/update/<qr_id>', methods=['POST'])
def admin_update_qr(qr_id):
    if not session.get('admin_logged_in'):
        return redirect(url_for('admin_login'))
    
    new_url = request.form.get('destination_url')
    if not new_url:
        return jsonify({'success': False, 'message': 'URL is required'})
    
    conn = sqlite3.connect('qr_codes.db')
    c = conn.cursor()
    c.execute('UPDATE qr_codes SET destination_url = ? WHERE id = ?', (new_url, qr_id))
    conn.commit()
    conn.close()
    
    return jsonify({'success': True, 'message': 'URL updated successfully'})

@app.route('/admin/delete/<qr_id>', methods=['POST'])
def admin_delete_qr(qr_id):
    if not session.get('admin_logged_in'):
        return redirect(url_for('admin_login'))
    
    conn = sqlite3.connect('qr_codes.db')
    c = conn.cursor()
    c.execute('SELECT logo_path FROM qr_codes WHERE id = ?', (qr_id,))
    result = c.fetchone()
    
    if result:
        # Delete logo file if exists
        if result[0] and os.path.exists(result[0]):
            os.remove(result[0])
        
        # Delete QR code image
        qr_path = os.path.join(app.config['QR_FOLDER'], f"{qr_id}.png")
        if os.path.exists(qr_path):
            os.remove(qr_path)
        
        # Delete from database
        c.execute('DELETE FROM qr_codes WHERE id = ?', (qr_id,))
        conn.commit()
    
    conn.close()
    flash('QR Code deleted successfully!', 'success')
    return redirect(url_for('admin_dashboard'))

if __name__ == '__main__':
    init_db()
    app.run(debug=True)