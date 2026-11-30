import streamlit as st
import sqlite3, hashlib, secrets, hmac, os
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path
import pandas as pd

st.set_page_config(page_title='Gym Manager', layout='wide')
DB = Path(os.environ.get('GYM_DB', str(Path(__file__).with_name('gym.db'))))
def connect():
    c=sqlite3.connect(DB); c.row_factory=sqlite3.Row; c.execute('PRAGMA foreign_keys=ON'); return c

def run(sql, args=()):
    with connect() as c:
        return c.execute(sql,args).lastrowid

def rows(sql,args=()):
    with connect() as c: return [dict(r) for r in c.execute(sql,args)]

def password_hash(password, salt=None):
    salt=salt or secrets.token_hex(16)
    return salt+':'+hashlib.pbkdf2_hmac('sha256',password.encode(),bytes.fromhex(salt),600000).hex()

def verify(password, stored):
    return hmac.compare_digest(password_hash(password,stored.split(':')[0]),stored)

def init():
    with connect() as c:
        c.executescript('''
        CREATE TABLE IF NOT EXISTS gyms(id INTEGER PRIMARY KEY, name TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS locations(id INTEGER PRIMARY KEY, gym INTEGER REFERENCES gyms(id), name TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS members(id INTEGER PRIMARY KEY, gym INTEGER REFERENCES gyms(id), location INTEGER REFERENCES locations(id), name TEXT NOT NULL, email TEXT NOT NULL, status TEXT DEFAULT 'Active', dues INTEGER NOT NULL, billing TEXT DEFAULT 'Manual', joined TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY, gym INTEGER REFERENCES gyms(id), username TEXT UNIQUE NOT NULL, password TEXT NOT NULL, role TEXT NOT NULL, member INTEGER REFERENCES members(id));
        CREATE TABLE IF NOT EXISTS charges(id INTEGER PRIMARY KEY, gym INTEGER REFERENCES gyms(id), member INTEGER REFERENCES members(id), location INTEGER REFERENCES locations(id), description TEXT, amount INTEGER CHECK(amount>0), due TEXT, period TEXT, UNIQUE(member,period));
        CREATE TABLE IF NOT EXISTS payments(id INTEGER PRIMARY KEY, gym INTEGER REFERENCES gyms(id), member INTEGER REFERENCES members(id), location INTEGER REFERENCES locations(id), amount INTEGER CHECK(amount>0), method TEXT, paid TEXT, reference TEXT);
        CREATE TABLE IF NOT EXISTS services(id INTEGER PRIMARY KEY, gym INTEGER REFERENCES gyms(id), name TEXT, price INTEGER CHECK(price>0));
        CREATE TABLE IF NOT EXISTS visits(id INTEGER PRIMARY KEY, gym INTEGER REFERENCES gyms(id), member INTEGER REFERENCES members(id), location INTEGER REFERENCES locations(id), time TEXT, result TEXT);
        CREATE TABLE IF NOT EXISTS feedback(id INTEGER PRIMARY KEY, gym INTEGER REFERENCES gyms(id), member INTEGER REFERENCES members(id), message TEXT, created TEXT, response TEXT DEFAULT '');
        ''')
init()

def cents(v): return int(Decimal(str(v))*100)
def money(v): return f'${v/100:,.2f}'
def table(data):
    if data: st.dataframe(pd.DataFrame(data),hide_index=True,use_container_width=True)
    else: st.info('No records yet.')
def balance(g,m):
    return rows('SELECT COALESCE((SELECT SUM(amount) FROM charges WHERE gym=? AND member=?),0)-COALESCE((SELECT SUM(amount) FROM payments WHERE gym=? AND member=?),0) AS total',(g,m,g,m))[0]['total']
def add_user(g,username,password,role,member=None):
    if not username.strip() or len(password)<12: raise ValueError('Username required; password must have at least 12 characters.')
    return run('INSERT INTO users(gym,username,password,role,member) VALUES(?,?,?,?,?)',(g,username.strip().lower(),password_hash(password),role,member))

st.title('Gym Manager')
st.caption('Version 1.0 • Local prototype • No live payment or door hardware connection')
if not rows('SELECT id FROM users LIMIT 1'):
    st.subheader('First-time setup')
    with st.form('setup'):
        gym=st.text_input('Gym business name'); loc=st.text_input('First location'); username=st.text_input('Owner username'); pw=st.text_input('Owner password (12+ characters)',type='password')
        if st.form_submit_button('Create business'):
            if not all(x.strip() for x in (gym,loc,username)) or len(pw)<12: st.error('Complete all fields and use a 12-character password.')
            else:
                with connect() as c:
                    g=c.execute('INSERT INTO gyms(name) VALUES(?)',(gym,)).lastrowid
                    c.execute('INSERT INTO locations(gym,name) VALUES(?,?)',(g,loc))
                    c.execute('INSERT INTO users(gym,username,password,role) VALUES(?,?,?,?)',(g,username.strip().lower(),password_hash(pw),'Owner'))
                st.rerun()
    st.stop()
if 'uid' not in st.session_state:
    with st.form('login'):
        name=st.text_input('Username'); pw=st.text_input('Password',type='password')
        if st.form_submit_button('Sign in'):
            u=rows('SELECT * FROM users WHERE username=?',(name.strip().lower(),))
            if u and verify(pw,u[0]['password']): st.session_state.uid=u[0]['id']; st.rerun()
            else: st.error('Invalid credentials.')
    st.stop()
u=rows('SELECT * FROM users WHERE id=?',(st.session_state.uid,))[0]; g=u['gym']; role=u['role']; mid=u['member']
st.sidebar.write(f"{rows('SELECT name FROM gyms WHERE id=?',(g,))[0]['name']} | {role}")
if st.sidebar.button('Sign out'): del st.session_state.uid; st.rerun()
locations={r['id']:r['name'] for r in rows('SELECT * FROM locations WHERE gym=?',(g,))}
members={r['id']:r for r in rows('SELECT * FROM members WHERE gym=?',(g,))}
def pick_member(key): return st.selectbox('Member',list(members),format_func=lambda m:f"{members[m]['name']} (#{m})",key=key)
def pick_location(key): return st.selectbox('Location',list(locations),format_func=locations.get,key=key)
def ledger(m):
    st.metric('Account balance',money(balance(g,m)))
    st.write('Charges'); table(rows('SELECT description,amount/100.0 AS dollars,due FROM charges WHERE gym=? AND member=? ORDER BY due DESC',(g,m)))
    st.write('Payments'); table(rows('SELECT amount/100.0 AS dollars,method,paid,reference FROM payments WHERE gym=? AND member=? ORDER BY paid DESC',(g,m)))
if role=='Member':
    if mid not in members: st.error('Member account unavailable.'); st.stop()
    st.header(members[mid]['name']); st.write('Membership:',members[mid]['status']); ledger(mid)
    with st.form('suggestion',clear_on_submit=True):
        msg=st.text_area('Comments or suggestions')
        if st.form_submit_button('Submit') and msg.strip(): run('INSERT INTO feedback(gym,member,message,created) VALUES(?,?,?,?)',(g,mid,msg.strip(),date.today().isoformat())); st.success('Feedback submitted.')
    table(rows('SELECT message,created,response FROM feedback WHERE gym=? AND member=?',(g,mid)))
    st.stop()
menu=['Dashboard','Members','Billing','Services','Access','Feedback']+(['Administration'] if role=='Owner' else [])
page=st.sidebar.radio('Navigation',menu)
if page=='Dashboard':
    a,b,c=st.columns(3); a.metric('Active members',sum(m['status']=='Active' for m in members.values())); b.metric('Outstanding balances',money(sum(max(0,balance(g,m)) for m in members))); c.metric('Payments this month',money(rows('SELECT COALESCE(SUM(amount),0) AS total FROM payments WHERE gym=? AND substr(paid,1,7)=?',(g,date.today().strftime('%Y-%m')))[0]['total']))
    table(rows('SELECT l.name AS location, COUNT(m.id) AS members FROM locations l LEFT JOIN members m ON m.location=l.id WHERE l.gym=? GROUP BY l.id',(g,)))
    table(rows('SELECT l.name AS location, SUM(p.amount)/100.0 AS payments FROM payments p JOIN locations l ON p.location=l.id WHERE p.gym=? GROUP BY l.id',(g,)))
elif page=='Members':
    with st.form('newmember'):
        name=st.text_input('Full name'); email=st.text_input('Email'); loc=pick_location('newloc'); dues=st.number_input('Monthly dues ($)',min_value=0.0,step=5.0); billing=st.selectbox('Billing preference',['Manual','Automatic (not connected)'])
        if st.form_submit_button('Add member'):
            if name.strip() and email.strip(): run('INSERT INTO members(gym,location,name,email,dues,billing,joined) VALUES(?,?,?,?,?,?,?)',(g,loc,name,email,cents(dues),billing,date.today().isoformat())); st.rerun()
            else: st.error('Name and email required.')
    q=st.text_input('Search members'); table([dict(id=m['id'],name=m['name'],email=m['email'],location=locations[m['location']],status=m['status'],dues=money(m['dues'])) for m in members.values() if q.lower() in (m['name']+' '+m['email']).lower()])
    if members:
        m=pick_member('editmember'); old=members[m]
        with st.form('edit'):
            name=st.text_input('Name',old['name']); email=st.text_input('Email',old['email']); status=st.selectbox('Status',['Active','Suspended','Cancelled','Expired'],index=['Active','Suspended','Cancelled','Expired'].index(old['status'])); loc=st.selectbox('Home location',list(locations),index=list(locations).index(old['location']),format_func=locations.get); dues=st.number_input('Dues ($)',min_value=0.0,value=old['dues']/100); billing=st.selectbox('Billing',['Manual','Automatic (not connected)'],index=int(old['billing']!='Manual'))
            if st.form_submit_button('Save changes'):
                if name.strip() and email.strip(): run('UPDATE members SET name=?,email=?,status=?,location=?,dues=?,billing=? WHERE gym=? AND id=?',(name,email,status,loc,cents(dues),billing,g,m)); st.rerun()
                else: st.error('Name and email required.')
elif page=='Billing':
    period=st.date_input('Billing month',date.today().replace(day=1)).replace(day=1).isoformat()
    if st.button('Generate monthly dues for active members'):
        with connect() as c:
            c.execute("INSERT OR IGNORE INTO charges(gym,member,location,description,amount,due,period) SELECT gym,id,location,'Monthly dues',dues,?,? FROM members WHERE gym=? AND status='Active' AND dues>0",(period,period[:7],g))
        st.success('Monthly charges generated; existing charges were skipped.')
    if members:
        m=pick_member('billmember'); ledger(m)
        with st.form('payment'):
            amount=st.number_input('Payment ($)',min_value=0.01,step=1.0); method=st.selectbox('Method',['Cash','Check','External card','External ACH','Simulated automatic']); ref=st.text_input('Receipt/reference (no card or bank details)'); loc=pick_location('payloc')
            if st.form_submit_button('Record payment'): run('INSERT INTO payments(gym,member,location,amount,method,paid,reference) VALUES(?,?,?,?,?,?,?)',(g,m,loc,cents(amount),method,date.today().isoformat(),ref)); st.rerun()
        with st.form('charge'):
            desc=st.text_input('Additional charge description'); amount=st.number_input('Charge ($)',min_value=0.01); due=st.date_input('Due date')
            if st.form_submit_button('Add charge') and desc.strip(): run('INSERT INTO charges(gym,member,location,description,amount,due) VALUES(?,?,?,?,?,?)',(g,m,members[m]['location'],desc,cents(amount),due.isoformat())); st.rerun()
elif page=='Services':
    with st.form('service'):
        name=st.text_input('Service name'); price=st.number_input('Price ($)',min_value=0.01)
        if st.form_submit_button('Create service') and name.strip(): run('INSERT INTO services(gym,name,price) VALUES(?,?,?)',(g,name,cents(price))); st.rerun()
    services={s['id']:s for s in rows('SELECT * FROM services WHERE gym=?',(g,))}; table([dict(name=s['name'],price=money(s['price'])) for s in services.values()])
    if members and services:
        with st.form('sell'):
            m=pick_member('servmember'); s=st.selectbox('Service',list(services),format_func=lambda i:services[i]['name']); loc=pick_location('servloc'); qty=st.number_input('Quantity',min_value=1,step=1)
            if st.form_submit_button('Charge member'): run('INSERT INTO charges(gym,member,location,description,amount,due) VALUES(?,?,?,?,?,?)',(g,m,loc,f"{qty} x {services[s]['name']}",qty*services[s]['price'],date.today().isoformat())); st.success('Service charged.')
    table(rows("SELECT m.name,c.description,c.amount/100.0 AS dollars,c.due FROM charges c JOIN members m ON c.member=m.id WHERE c.gym=? AND c.period IS NULL",(g,)))
elif page=='Access':
    st.info('Prototype policy: active members may enter any location. Balances are displayed but do not automatically block access.')
    if members:
        m=pick_member('visitmember'); loc=pick_location('visitloc'); st.write('Balance:',money(balance(g,m)))
        if st.button('Check access and record visit'):
            result='Allowed' if members[m]['status']=='Active' else 'Denied'; run('INSERT INTO visits(gym,member,location,time,result) VALUES(?,?,?,?,?)',(g,m,loc,datetime.now().isoformat(timespec='seconds'),result)); (st.success if result=='Allowed' else st.error)(result)
    table(rows('SELECT m.name,l.name AS location,v.time,v.result FROM visits v JOIN members m ON v.member=m.id JOIN locations l ON v.location=l.id WHERE v.gym=? ORDER BY v.id DESC',(g,)))
elif page=='Feedback':
    feedback=rows('SELECT f.*,m.name FROM feedback f JOIN members m ON f.member=m.id WHERE f.gym=? ORDER BY f.id DESC',(g,))
    for f in feedback:
        with st.expander(f"{f['name']} — {f['created']}"):
            st.write(f['message']); response=st.text_area('Response',f['response'],key=f"r{f['id']}")
            if st.button('Save response',key=f"b{f['id']}"): run('UPDATE feedback SET response=? WHERE gym=? AND id=?',(response,g,f['id'])); st.success('Saved.')
elif page=='Administration':
    with st.form('location'):
        name=st.text_input('New location name')
        if st.form_submit_button('Add location') and name.strip(): run('INSERT INTO locations(gym,name) VALUES(?,?)',(g,name)); st.rerun()
    table(rows('SELECT id,name FROM locations WHERE gym=?',(g,)))
    account_role=st.selectbox('Account type',['Staff','Member']); member=pick_member('accountmember') if account_role=='Member' and members else None
    with st.form('account'):
        username=st.text_input('New username'); pw=st.text_input('Temporary password (12+ characters)',type='password')
        if st.form_submit_button('Create account'):
            try:
                if account_role=='Member' and member is None: raise ValueError('Create a member first.')
                add_user(g,username,pw,account_role,member); st.success('Account created.')
            except (ValueError,sqlite3.IntegrityError) as e: st.error('Invalid or duplicate account: '+str(e))
    table(rows('SELECT username,role FROM users WHERE gym=?',(g,)))
    for t in ['members','charges','payments','visits','feedback']:
        data=pd.DataFrame(rows(f'SELECT * FROM {t} WHERE gym=?',(g,))); st.download_button(f'Export {t} CSV',data.to_csv(index=False),f'{t}.csv',key=t)
