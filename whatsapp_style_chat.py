from flask import Flask, render_template, request, redirect, session, flash
import secrets
import json
import os
import hashlib
import base64
from datetime import datetime

app = Flask(__name__)
app.secret_key = secrets.token_hex(32)

# Dosyalar
USERS_FILE = 'chat_users.json'
CHAT_FILE = 'chat_messages.json'

def hash_password(password, salt=None):
    """Şifreyi güvenli şekilde hash'le"""
    if salt is None:
        salt = secrets.token_hex(16)
    
    password_hash = hashlib.pbkdf2_hmac('sha256', 
                                      password.encode('utf-8'), 
                                      salt.encode('utf-8'), 
                                      100000)
    return {
        'hash': base64.b64encode(password_hash).decode('utf-8'),
        'salt': salt
    }

def verify_password(password, stored_hash_data):
    """Şifreyi doğrula"""
    password_hash = hashlib.pbkdf2_hmac('sha256', 
                                      password.encode('utf-8'), 
                                      stored_hash_data['salt'].encode('utf-8'), 
                                      100000)
    computed_hash = base64.b64encode(password_hash).decode('utf-8')
    return computed_hash == stored_hash_data['hash']

def load_data(filename, default_data):
    if os.path.exists(filename):
        try:
            with open(filename, 'r', encoding='utf-8') as f:
                return json.load(f)
        except:
            return default_data
    return default_data

def save_data(filename, data):
    try:
        with open(filename, 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        return True
    except:
        return False

@app.route('/')
def index():
    if 'username' in session:
        return redirect('/chat')
    return render_template('whatsapp_index.html')

@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        username = request.form.get('username', '').strip()
        password = request.form.get('password', '')
        confirm_password = request.form.get('confirm_password', '')
        status = request.form.get('status', 'Çevrimiçi')
        
        # Validasyon
        if not username or len(username) < 3:
            flash('Kullanıcı adı en az 3 karakter olmalı', 'error')
            return render_template('whatsapp_register.html')
        
        if not password or len(password) < 6:
            flash('Şifre en az 6 karakter olmalı', 'error')
            return render_template('whatsapp_register.html')
        
        if password != confirm_password:
            flash('Şifreler eşleşmiyor', 'error')
            return render_template('whatsapp_register.html')
        
        users = load_data(USERS_FILE, {})
        
        if username in users:
            flash('Bu kullanıcı adı zaten kullanılıyor', 'error')
            return render_template('whatsapp_register.html')
        
        # Yeni kullanıcı
        password_data = hash_password(password)
        
        users[username] = {
            'password': password_data,
            'status': status,
            'profile_pic': f"https://ui-avatars.com/api/?name={username}&background=random&color=fff",
            'last_seen': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
            'created': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
            'contacts': []
        }
        
        if save_data(USERS_FILE, users):
            session['username'] = username
            flash('Başarıyla kayıt oldunuz!', 'success')
            return redirect('/chat')
        else:
            flash('Kayıt hatası', 'error')
    
    return render_template('whatsapp_register.html')

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form.get('username', '').strip()
        password = request.form.get('password', '')
        
        if not username or not password:
            flash('Kullanıcı adı ve şifre girin', 'error')
            return render_template('whatsapp_login.html')
        
        users = load_data(USERS_FILE, {})
        
        if username in users:
            if verify_password(password, users[username]['password']):
                session['username'] = username
                # Son görülme güncelle
                users[username]['last_seen'] = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
                save_data(USERS_FILE, users)
                flash('Hoş geldiniz!', 'success')
                return redirect('/chat')
            else:
                flash('Hatalı şifre', 'error')
        else:
            flash('Kullanıcı bulunamadı', 'error')
    
    return render_template('whatsapp_login.html')

@app.route('/logout')
def logout():
    if 'username' in session:
        users = load_data(USERS_FILE, {})
        if session['username'] in users:
            users[session['username']]['last_seen'] = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
            save_data(USERS_FILE, users)
    
    session.clear()
    flash('Güvenli şekilde çıkış yapıldı', 'info')
    return redirect('/')

@app.route('/chat')
def chat():
    if 'username' not in session:
        return redirect('/')
    
    username = session['username']
    users = load_data(USERS_FILE, {})
    chats = load_data(CHAT_FILE, [])
    
    # Aktif kullanıcıları güncelle
    for user in users:
        if user != username:
            # Son 5 dakika içinde aktif olanlar çevrimiçi
            try:
                last_seen = datetime.strptime(users[user]['last_seen'], '%Y-%m-%d %H:%M:%S')
                if (datetime.now() - last_seen).seconds < 300:
                    users[user]['status'] = 'Çevrimiçi'
                else:
                    users[user]['status'] = 'Çevrimdışı'
            except:
                users[user]['status'] = 'Çevrimdışı'
    
    save_data(USERS_FILE, users)
    
    # Kullanıcı listesi (kendisi hariç)
    other_users = []
    for user, data in users.items():
        if user != username:
            other_users.append({
                'username': user,
                'status': data['status'],
                'profile_pic': data['profile_pic'],
                'last_seen': data['last_seen']
            })
    
    # Son mesajları al
    recent_chats = []
    for chat in chats[-20:]:  # Son 20 mesaj
        if chat['sender'] == username or chat['receiver'] == username:
            other_user = chat['receiver'] if chat['sender'] == username else chat['sender']
            recent_chats.append({
                'user': other_user,
                'last_message': chat['message'][:50] + '...' if len(chat['message']) > 50 else chat['message'],
                'time': chat['time'][-5:]
            })
    
    return render_template('whatsapp_chat.html', 
                         username=username,
                         users=other_users,
                         recent_chats=recent_chats,
                         user_info=users[username])

@app.route('/send_message', methods=['POST'])
def send_message():
    if 'username' not in session:
        return redirect('/')
    
    sender = session['username']
    receiver = request.form.get('receiver', '').strip()
    message = request.form.get('message', '').strip()
    
    if not receiver or not message:
        flash('Alıcı ve mesaj girin', 'error')
        return redirect('/chat')
    
    users = load_data(USERS_FILE, {})
    
    if receiver not in users:
        flash('Kullanıcı bulunamadı', 'error')
        return redirect('/chat')
    
    # Yeni mesaj
    chats = load_data(CHAT_FILE, [])
    new_message = {
        'id': len(chats) + 1,
        'sender': sender,
        'receiver': receiver,
        'message': message,
        'time': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
        'read': False
    }
    
    chats.append(new_message)
    
    # Kişi listesine ekle
    if receiver not in users[sender]['contacts']:
        users[sender]['contacts'].append(receiver)
    if sender not in users[receiver]['contacts']:
        users[receiver]['contacts'].append(sender)
    
    save_data(CHAT_FILE, chats)
    save_data(USERS_FILE, users)
    
    return redirect(f'/chat/{receiver}')

@app.route('/chat/<username>')
def chat_with_user(username):
    if 'username' not in session:
        return redirect('/')
    
    current_user = session['username']
    users = load_data(USERS_FILE, {})
    chats = load_data(CHAT_FILE, [])
    
    if username not in users:
        flash('Kullanıcı bulunamadı', 'error')
        return redirect('/chat')
    
    # İki kullanıcı arasındaki mesajları al
    user_chats = []
    for chat in chats:
        if (chat['sender'] == current_user and chat['receiver'] == username) or \
           (chat['sender'] == username and chat['receiver'] == current_user):
            user_chats.append(chat)
    
    # Mesajları okundu olarak işaretle
    for chat in user_chats:
        if chat['receiver'] == current_user and not chat['read']:
            chat['read'] = True
    
    save_data(CHAT_FILE, chats)
    
    # Kişi listesi
    other_users = []
    for user, data in users.items():
        if user != current_user:
            other_users.append({
                'username': user,
                'status': data['status'],
                'profile_pic': data['profile_pic'],
                'last_seen': data['last_seen']
            })
    
    return render_template('whatsapp_conversation.html',
                         current_user=current_user,
                         chat_user=username,
                         user_info=users[username],
                         users=other_users,
                         chats=user_chats)

@app.route('/profile')
def profile():
    if 'username' not in session:
        return redirect('/')
    
    username = session['username']
    users = load_data(USERS_FILE, {})
    
    return render_template('whatsapp_profile.html', 
                         username=username,
                         user_info=users[username])

@app.route('/update_status', methods=['POST'])
def update_status():
    if 'username' not in session:
        return redirect('/')
    
    username = session['username']
    status = request.form.get('status', 'Çevrimiçi')
    
    users = load_data(USERS_FILE, {})
    if username in users:
        users[username]['status'] = status
        save_data(USERS_FILE, users)
    
    return redirect('/profile')

if __name__ == '__main__':
    print("WhatsApp Stil Sohbet Sistemi Baslatiliyor...")
    print("Tarayicidan http://localhost:5000 adresine gidin")
    app.run(host='0.0.0.0', port=5000, debug=True)
