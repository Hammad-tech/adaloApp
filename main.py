from fastapi import FastAPI, Request, HTTPException
from fastapi.responses import RedirectResponse, HTMLResponse
from fastapi.middleware.cors import CORSMiddleware
import os, json, time, hashlib, base64, secrets, requests
import logging

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("gcal")

def _raise_google_error(action: str, resp):
    """Raise an HTTPException with Google's error body included."""
    try:
        google_err = resp.json()
    except Exception:
        google_err = {"raw": resp.text}
    raise HTTPException(
        status_code=resp.status_code,
        detail={"action": action, "google_error": google_err}
    )

# Load environment variables
try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

# Configuration
GOOGLE_CLIENT_ID = os.getenv("GOOGLE_CLIENT_ID")
GOOGLE_CLIENT_SECRET = os.getenv("GOOGLE_CLIENT_SECRET")
GOOGLE_REDIRECT_URI = os.getenv("GOOGLE_REDIRECT_URI")
ADALO_APP_ID = os.getenv("ADALO_APP_ID")  # NEW: Your Adalo App ID
ADALO_API_KEY = os.getenv("ADALO_API_KEY")  # NEW: Your Adalo API Key
ADALO_DEEP_LINK = os.getenv("ADALO_DEEP_LINK", "")  # Optional deep link

if not GOOGLE_CLIENT_ID or not GOOGLE_CLIENT_SECRET or not GOOGLE_REDIRECT_URI:
    raise RuntimeError("Google OAuth credentials must be set in environment variables.")

app = FastAPI()

# CORS middleware for Adalo
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # In production, restrict to Adalo domains
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Storage
token_store = {}
tokens_file = "tokens.json"
if os.path.isfile(tokens_file):
    try:
        with open(tokens_file, 'r') as f:
            token_store = json.load(f)
    except json.JSONDecodeError:
        token_store = {}

pending_auth = {}

def save_tokens():
    """Persist tokens to disk"""
    with open(tokens_file, 'w') as f:
        json.dump(token_store, f)

def update_adalo_user(adalo_user_id: str, calendar_connected: bool):
    """
    Update Adalo user's CalendarConnected field.
    Note: This requires Adalo API access (paid plans).
    On free plan, we'll skip this and handle verification in Adalo.
    """
    if not ADALO_APP_ID or not ADALO_API_KEY:
        logger.info("Adalo API credentials not set (free plan). Will verify via status endpoint instead.")
        return False
    
    try:
        url = f"https://api.adalo.com/v0/apps/{ADALO_APP_ID}/collections/users/{adalo_user_id}"
        headers = {
            "Authorization": f"Bearer {ADALO_API_KEY}",
            "Content-Type": "application/json"
        }
        data = {"CalendarConnected": calendar_connected}
        
        resp = requests.put(url, json=data, headers=headers)
        if resp.status_code in (200, 204):
            logger.info(f"Updated Adalo user {adalo_user_id}: CalendarConnected={calendar_connected}")
            return True
        else:
            logger.error(f"Failed to update Adalo: {resp.status_code} - {resp.text}")
            return False
    except Exception as e:
        logger.error(f"Error updating Adalo: {e}")
        return False

def generate_pkce_verifier_challenge():
    """Generate PKCE code verifier and challenge"""
    verifier = secrets.token_urlsafe(64)
    challenge = base64.urlsafe_b64encode(
        hashlib.sha256(verifier.encode()).digest()
    ).rstrip(b'=').decode('ascii')
    return verifier, challenge

def get_valid_token(user_id: str) -> str:
    """Get valid access token, refreshing if needed"""
    tokens = token_store.get(user_id)
    if not tokens:
        return None
    
    if time.time() >= tokens.get("expires_at", 0):
        refresh_token = tokens.get("refresh_token")
        if not refresh_token:
            return None
        
        data = {
            "client_id": GOOGLE_CLIENT_ID,
            "client_secret": GOOGLE_CLIENT_SECRET,
            "grant_type": "refresh_token",
            "refresh_token": refresh_token
        }
        resp = requests.post("https://oauth2.googleapis.com/token", data=data)
        if resp.status_code != 200:
            token_store.pop(user_id, None)
            save_tokens()
            return None
        
        new_tokens = resp.json()
        tokens["access_token"] = new_tokens.get("access_token")
        tokens["expires_at"] = time.time() + new_tokens.get("expires_in", 0) - 5
        tokens["scope"] = new_tokens.get("scope", tokens.get("scope"))
        tokens["token_type"] = new_tokens.get("token_type", tokens.get("token_type"))
        if new_tokens.get("refresh_token"):
            tokens["refresh_token"] = new_tokens.get("refresh_token")
        token_store[user_id] = tokens
        save_tokens()
    
    return token_store[user_id]["access_token"]

# ===== HEALTH CHECK ENDPOINT =====
@app.get("/")
def health_check():
    """Health check endpoint"""
    return {
        "status": "healthy",
        "service": "Google Calendar OAuth Backend",
        "timestamp": time.time()
    }

# ===== OAUTH FLOW =====
@app.get("/auth/initiate")
def initiate_oauth(user_id: str):
    """
    Initiate Google OAuth flow.
    Called from Adalo with user_id parameter.
    """
    logger.info(f"Initiating OAuth for user_id: {user_id}")
    
    code_verifier, code_challenge = generate_pkce_verifier_challenge()
    state = secrets.token_urlsafe(16)
    
    pending_auth[state] = {
        "user_id": user_id,
        "code_verifier": code_verifier
    }
    
    params = {
        "response_type": "code",
        "client_id": GOOGLE_CLIENT_ID,
        "redirect_uri": GOOGLE_REDIRECT_URI,
        "scope": "https://www.googleapis.com/auth/calendar",
        "state": state,
        "code_challenge": code_challenge,
        "code_challenge_method": "S256",
        "access_type": "offline",
        "prompt": "consent"
    }
    
    google_auth_url = "https://accounts.google.com/o/oauth2/v2/auth?" + "&".join(
        f"{k}={requests.utils.requote_uri(v)}" for k, v in params.items()
    )
    
    return RedirectResponse(google_auth_url)

@app.get("/auth/callback")
def oauth_callback(code: str = None, state: str = None, error: str = None):
    """
    OAuth callback from Google.
    Exchanges code for tokens and updates Adalo.
    """
    if error:
        logger.error(f"OAuth error: {error}")
        return HTMLResponse(f"""
            <html>
                <body style="font-family: Arial; text-align: center; padding: 50px;">
                    <h2>❌ Authorization Failed</h2>
                    <p>Error: {error}</p>
                    <p>Please close this window and try again.</p>
                </body>
            </html>
        """, status_code=400)
    
    if not code or not state or state not in pending_auth:
        raise HTTPException(status_code=400, detail="Invalid state or missing code")
    
    entry = pending_auth.pop(state)
    user_id = entry["user_id"]
    code_verifier = entry["code_verifier"]
    
    logger.info(f"Processing OAuth callback for user_id: {user_id}")
    
    # Exchange code for tokens
    token_data = {
        "code": code,
        "client_id": GOOGLE_CLIENT_ID,
        "client_secret": GOOGLE_CLIENT_SECRET,
        "redirect_uri": GOOGLE_REDIRECT_URI,
        "grant_type": "authorization_code",
        "code_verifier": code_verifier
    }
    
    resp = requests.post("https://oauth2.googleapis.com/token", data=token_data)
    if resp.status_code != 200:
        logger.error(f"Token exchange failed: {resp.text}")
        return HTMLResponse("""
            <html>
                <body style="font-family: Arial; text-align: center; padding: 50px;">
                    <h2>❌ Failed to Retrieve Access Token</h2>
                    <p>Please close this window and try again.</p>
                </body>
            </html>
        """, status_code=400)
    
    tokens = resp.json()
    access_token = tokens.get("access_token")
    refresh_token = tokens.get("refresh_token")
    expires_in = tokens.get("expires_in", 0)
    
    if not access_token:
        return HTMLResponse("""
            <html>
                <body style="font-family: Arial; text-align: center; padding: 50px;">
                    <h2>❌ Authorization Failed</h2>
                    <p>No access token received.</p>
                </body>
            </html>
        """, status_code=400)
    
    # Store tokens
    token_store[user_id] = {
        "access_token": access_token,
        "refresh_token": refresh_token,
        "expires_at": time.time() + expires_in - 5,
        "scope": tokens.get("scope"),
        "token_type": tokens.get("token_type")
    }
    save_tokens()
    
    logger.info(f"Tokens stored successfully for user_id: {user_id}")
    
    # Update Adalo user record
    update_adalo_user(user_id, True)
    
    # Return success page
    success_html = f"""
    <html>
        <head>
            <meta name="viewport" content="width=device-width, initial-scale=1.0">
            <style>
                body {{
                    font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Arial, sans-serif;
                    background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
                    display: flex;
                    justify-content: center;
                    align-items: center;
                    min-height: 100vh;
                    margin: 0;
                }}
                .container {{
                    background: white;
                    border-radius: 20px;
                    padding: 40px;
                    box-shadow: 0 20px 60px rgba(0,0,0,0.3);
                    text-align: center;
                    max-width: 400px;
                }}
                .checkmark {{
                    font-size: 60px;
                    color: #4CAF50;
                    margin-bottom: 20px;
                }}
                h1 {{
                    color: #333;
                    margin: 0 0 10px 0;
                }}
                p {{
                    color: #666;
                    line-height: 1.6;
                }}
                .button {{
                    display: inline-block;
                    margin-top: 20px;
                    padding: 12px 30px;
                    background: #667eea;
                    color: white;
                    text-decoration: none;
                    border-radius: 25px;
                    font-weight: bold;
                }}
            </style>
        </head>
        <body>
            <div class="container">
                <div class="checkmark">✓</div>
                <h1>Calendar Connected!</h1>
                <p>Your Google Calendar has been successfully linked.</p>
                <p><strong>You can now close this window and return to the app.</strong></p>
                {"" if not ADALO_DEEP_LINK else f'<a href="{ADALO_DEEP_LINK}" class="button">Return to App</a>'}
            </div>
        </body>
    </html>
    """
    
    return HTMLResponse(success_html)

# ===== STATUS CHECK ENDPOINT =====
@app.get("/auth/status")
def check_auth_status(user_id: str):
    """
    Check if user has connected their calendar.
    Used by Adalo to verify connection status.
    """
    is_connected = user_id in token_store and token_store[user_id].get("access_token") is not None
    
    return {
        "user_id": user_id,
        "connected": is_connected,
        "has_refresh_token": token_store.get(user_id, {}).get("refresh_token") is not None if is_connected else False
    }

# ===== CALENDAR OPERATIONS =====
@app.get("/events")
def list_events(user_id: str, from_date: str = None, to_date: str = None, max_results: int = None):
    """List events from user's calendar"""
    token = get_valid_token(user_id)
    if not token:
        raise HTTPException(status_code=401, detail="User not authorized or token expired")
    
    params = {}
    if from_date:
        params["timeMin"] = from_date
    if to_date:
        params["timeMax"] = to_date
    if from_date or to_date:
        params["singleEvents"] = "True"
        params["orderBy"] = "startTime"
        if max_results:
            params["maxResults"] = str(max_results)
    else:
        params["timeMin"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        params["singleEvents"] = "True"
        params["orderBy"] = "startTime"
        params["maxResults"] = str(max_results or 10)
    
    url = "https://www.googleapis.com/calendar/v3/calendars/primary/events"
    headers = {"Authorization": f"Bearer {token}"}
    res = requests.get(url, headers=headers, params=params)
    
    if res.status_code == 401:
        new_token = get_valid_token(user_id)
        if not new_token:
            raise HTTPException(status_code=401, detail="Google token expired. Re-connect required.")
        headers["Authorization"] = f"Bearer {new_token}"
        res = requests.get(url, headers=headers, params=params)
    
    if res.status_code != 200:
        raise HTTPException(status_code=res.status_code, detail="Failed to fetch events")
    
    data = res.json()
    events = []
    for item in data.get("items", []):
        event_obj = {
            "id": item.get("id"),
            "summary": item.get("summary"),
            "description": item.get("description"),
            "location": item.get("location")
        }
        if item.get("start"):
            start = item["start"]
            event_obj["start_time"] = start.get("dateTime") or start.get("date")
        if item.get("end"):
            end = item["end"]
            event_obj["end_time"] = end.get("dateTime") or end.get("date")
        events.append(event_obj)
    
    return {"events": events}

@app.post("/events")
async def create_event(user_id: str, request: Request):
    """Create a new calendar event"""
    token = get_valid_token(user_id)
    if not token:
        raise HTTPException(status_code=401, detail="User not authorized or token expired")
    
    try:
        event = await request.json()
        logger.info(f"Received event data: {event}")
    except Exception as e:
        logger.error(f"Failed to parse request body: {e}")
        raise HTTPException(status_code=400, detail=f"Invalid JSON body: {str(e)}")
    
    if "summary" not in event or "start" not in event or "end" not in event:
        raise HTTPException(status_code=400, detail="Missing required fields: summary, start, end")
    
    payload = {"summary": event["summary"]}
    if event.get("description"):
        payload["description"] = event["description"]
    if event.get("location"):
        payload["location"] = event["location"]
    
    timezone = event.get("timezone")
    if timezone:
        payload["start"] = {"dateTime": event["start"], "timeZone": timezone}
        payload["end"] = {"dateTime": event["end"], "timeZone": timezone}
    else:
        def has_offset(dt: str) -> bool:
            return dt.endswith("Z") or "+" in dt or dt.endswith("z")
        
        start_time = event["start"]
        end_time = event["end"]
        payload["start"] = {"dateTime": start_time if has_offset(start_time) else start_time + "Z"}
        payload["end"] = {"dateTime": end_time if has_offset(end_time) else end_time + "Z"}
    
    logger.info(f"Sending payload to Google: {payload}")
    
    url = "https://www.googleapis.com/calendar/v3/calendars/primary/events"
    headers = {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}
    res = requests.post(url, headers=headers, json=payload)
    
    if res.status_code == 401:
        new_token = get_valid_token(user_id)
        if not new_token:
            raise HTTPException(status_code=401, detail="Token expired. Re-connect required.")
        headers["Authorization"] = f"Bearer {new_token}"
        res = requests.post(url, headers=headers, json=payload)
    
    if res.status_code not in (200, 201):
        logger.error(f"Google API error: {res.text}")
        _raise_google_error("create_event", res)
    
    created = res.json()
    result = {
        "id": created.get("id"),
        "summary": created.get("summary"),
        "description": created.get("description"),
        "location": created.get("location"),
        "start_time": created.get("start", {}).get("dateTime") or created.get("start", {}).get("date"),
        "end_time": created.get("end", {}).get("dateTime") or created.get("end", {}).get("date")
    }
    return {"event": result}

@app.put("/events/{event_id}")
async def update_event(event_id: str, user_id: str, request: Request):
    """Update an existing event"""
    token = get_valid_token(user_id)
    if not token:
        raise HTTPException(status_code=401, detail="User not authorized")
    
    try:
        updates = await request.json()
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Invalid JSON: {str(e)}")
    
    payload = {}
    for field in ["summary", "description", "location"]:
        if field in updates:
            payload[field] = updates[field]
    
    timezone = updates.get("timezone")
    if "start" in updates:
        start_time = updates["start"]
        if timezone:
            payload["start"] = {"dateTime": start_time, "timeZone": timezone}
        else:
            payload["start"] = {"dateTime": start_time if (start_time.endswith("Z") or "+" in start_time) else start_time + "Z"}
    
    if "end" in updates:
        end_time = updates["end"]
        if timezone:
            payload["end"] = {"dateTime": end_time, "timeZone": timezone}
        else:
            payload["end"] = {"dateTime": end_time if (end_time.endswith("Z") or "+" in end_time) else end_time + "Z"}
    
    if not payload:
        raise HTTPException(status_code=400, detail="No valid fields provided")
    
    url = f"https://www.googleapis.com/calendar/v3/calendars/primary/events/{event_id}"
    headers = {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}
    res = requests.patch(url, headers=headers, json=payload)
    
    if res.status_code == 401:
        new_token = get_valid_token(user_id)
        if not new_token:
            raise HTTPException(status_code=401, detail="Token expired")
        headers["Authorization"] = f"Bearer {new_token}"
        res = requests.patch(url, headers=headers, json=payload)
    
    if res.status_code != 200:
        _raise_google_error("update_event", res)
    
    updated = res.json()
    result = {
        "id": updated.get("id"),
        "summary": updated.get("summary"),
        "description": updated.get("description"),
        "location": updated.get("location"),
        "start_time": updated.get("start", {}).get("dateTime") or updated.get("start", {}).get("date"),
        "end_time": updated.get("end", {}).get("dateTime") or updated.get("end", {}).get("date")
    }
    return {"event": result}

@app.delete("/events/{event_id}")
def delete_event(event_id: str, user_id: str):
    """Delete an event"""
    token = get_valid_token(user_id)
    if not token:
        raise HTTPException(status_code=401, detail="User not authorized")
    
    url = f"https://www.googleapis.com/calendar/v3/calendars/primary/events/{event_id}"
    headers = {"Authorization": f"Bearer {token}"}
    res = requests.delete(url, headers=headers)
    
    if res.status_code == 401:
        new_token = get_valid_token(user_id)
        if not new_token:
            raise HTTPException(status_code=401, detail="Token expired")
        headers["Authorization"] = f"Bearer {new_token}"
        res = requests.delete(url, headers=headers)
    
    if res.status_code not in (200, 204):
        raise HTTPException(status_code=res.status_code, detail="Failed to delete event")
    
    return {"deleted": True}