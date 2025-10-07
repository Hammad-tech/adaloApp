import requests
from datetime import datetime, timedelta

# Base URL of your FastAPI server
BASE_URL = "http://127.0.0.1:8000"

# User ID (make sure this user has completed OAuth flow)
USER_ID = "123"

# Test 1: Create a simple event with proper datetime format
def test_create_event():
    # Calculate start and end times (1 hour from now, duration 1 hour)
    start_time = datetime.utcnow() + timedelta(hours=1)
    end_time = start_time + timedelta(hours=1)
    
    # Format as ISO 8601 with Z suffix (UTC)
    event_data = {
        "summary": "Test Meeting",
        "description": "This is a test event created via API",
        "location": "Office",
        "start": start_time.strftime("%Y-%m-%dT%H:%M:%S.000Z"),
        "end": end_time.strftime("%Y-%m-%dT%H:%M:%S.000Z")
    }
    
    print(f"Creating event with data: {event_data}")
    
    response = requests.post(
        f"{BASE_URL}/events",
        params={"user_id": USER_ID},
        json=event_data,  # Use json parameter, not data
        headers={"Content-Type": "application/json"}
    )
    
    print(f"Status Code: {response.status_code}")
    print(f"Response: {response.json()}")
    
    return response

# Test 2: Create event with timezone
def test_create_event_with_timezone():
    start_time = datetime.utcnow() + timedelta(hours=2)
    end_time = start_time + timedelta(hours=1)
    
    event_data = {
        "summary": "Meeting with Timezone",
        "description": "Test event with timezone",
        "start": start_time.strftime("%Y-%m-%dT%H:%M:%S"),
        "end": end_time.strftime("%Y-%m-%dT%H:%M:%S"),
        "timezone": "America/New_York"
    }
    
    print(f"Creating event with timezone: {event_data}")
    
    response = requests.post(
        f"{BASE_URL}/events",
        params={"user_id": USER_ID},
        json=event_data,
        headers={"Content-Type": "application/json"}
    )
    
    print(f"Status Code: {response.status_code}")
    print(f"Response: {response.json()}")
    
    return response

# Test 3: Minimal event (just required fields)
def test_minimal_event():
    start_time = datetime.utcnow() + timedelta(hours=3)
    end_time = start_time + timedelta(minutes=30)
    
    event_data = {
        "summary": "Quick Meeting",
        "start": start_time.isoformat() + "Z",
        "end": end_time.isoformat() + "Z"
    }
    
    print(f"Creating minimal event: {event_data}")
    
    response = requests.post(
        f"{BASE_URL}/events",
        params={"user_id": USER_ID},
        json=event_data,
        headers={"Content-Type": "application/json"}
    )
    
    print(f"Status Code: {response.status_code}")
    print(f"Response: {response.json()}")
    
    return response

# Test 4: Update an event
def test_update_event(event_id):
    """Update an existing event"""
    start_time = datetime.utcnow() + timedelta(hours=5)
    end_time = start_time + timedelta(hours=2)
    
    update_data = {
        "summary": "UPDATED: Important Meeting",
        "description": "This event has been updated",
        "location": "Conference Room B",
        "start": start_time.strftime("%Y-%m-%dT%H:%M:%S.000Z"),
        "end": end_time.strftime("%Y-%m-%dT%H:%M:%S.000Z")
    }
    
    print(f"Updating event {event_id} with: {update_data}")
    
    response = requests.put(
        f"{BASE_URL}/events/{event_id}",
        params={"user_id": USER_ID},
        json=update_data,
        headers={"Content-Type": "application/json"}
    )
    
    print(f"Status Code: {response.status_code}")
    print(f"Response: {response.json()}")
    
    return response

# Test 5: Partial update (only summary)
def test_partial_update(event_id):
    """Update only specific fields"""
    update_data = {
        "summary": "UPDATED: Quick Sync"
    }
    
    print(f"Partial update of event {event_id}: {update_data}")
    
    response = requests.put(
        f"{BASE_URL}/events/{event_id}",
        params={"user_id": USER_ID},
        json=update_data,
        headers={"Content-Type": "application/json"}
    )
    
    print(f"Status Code: {response.status_code}")
    print(f"Response: {response.json()}")
    
    return response

# Test 6: Update with timezone
def test_update_with_timezone(event_id):
    """Update event with timezone specification"""
    start_time = datetime.utcnow() + timedelta(days=1)
    end_time = start_time + timedelta(hours=1, minutes=30)
    
    update_data = {
        "summary": "Rescheduled Meeting",
        "start": start_time.strftime("%Y-%m-%dT%H:%M:%S"),
        "end": end_time.strftime("%Y-%m-%dT%H:%M:%S"),
        "timezone": "Asia/Karachi"
    }
    
    print(f"Updating event {event_id} with timezone: {update_data}")
    
    response = requests.put(
        f"{BASE_URL}/events/{event_id}",
        params={"user_id": USER_ID},
        json=update_data,
        headers={"Content-Type": "application/json"}
    )
    
    print(f"Status Code: {response.status_code}")
    print(f"Response: {response.json()}")
    
    return response

# Test 7: Delete an event
def test_delete_event(event_id):
    """Delete an event"""
    print(f"Deleting event {event_id}")
    
    response = requests.delete(
        f"{BASE_URL}/events/{event_id}",
        params={"user_id": USER_ID}
    )
    
    print(f"Status Code: {response.status_code}")
    print(f"Response: {response.json()}")
    
    return response

# Test 8: List events
def test_list_events():
    """List all events"""
    print("Fetching all events")
    
    response = requests.get(
        f"{BASE_URL}/events",
        params={"user_id": USER_ID}
    )
    
    print(f"Status Code: {response.status_code}")
    events = response.json().get("events", [])
    print(f"Found {len(events)} events:")
    for event in events:
        print(f"  - {event.get('summary')} (ID: {event.get('id')})")
    
    return response

# Test 9: Try to update non-existent event
def test_update_nonexistent_event():
    """Try to update an event that doesn't exist"""
    fake_id = "nonexistent_event_id_12345"
    update_data = {"summary": "This should fail"}
    
    print(f"Attempting to update non-existent event: {fake_id}")
    
    response = requests.put(
        f"{BASE_URL}/events/{fake_id}",
        params={"user_id": USER_ID},
        json=update_data,
        headers={"Content-Type": "application/json"}
    )
    
    print(f"Status Code: {response.status_code}")
    print(f"Response: {response.json()}")
    
    return response

# Test 10: Try to delete non-existent event
def test_delete_nonexistent_event():
    """Try to delete an event that doesn't exist"""
    fake_id = "nonexistent_event_id_12345"
    
    print(f"Attempting to delete non-existent event: {fake_id}")
    
    response = requests.delete(
        f"{BASE_URL}/events/{fake_id}",
        params={"user_id": USER_ID}
    )
    
    print(f"Status Code: {response.status_code}")
    print(f"Response: {response.json()}")
    
    return response

if __name__ == "__main__":
    created_event_ids = []
    
    # CREATE TESTS
    print("=" * 60)
    print("Test 1: Create Event with Full Details")
    print("=" * 60)
    try:
        resp = test_create_event()
        if resp.status_code == 200:
            created_event_ids.append(resp.json()["event"]["id"])
    except Exception as e:
        print(f"Error: {e}")
    
    print("\n" + "=" * 60)
    print("Test 2: Create Event with Timezone")
    print("=" * 60)
    try:
        resp = test_create_event_with_timezone()
        if resp.status_code == 200:
            created_event_ids.append(resp.json()["event"]["id"])
    except Exception as e:
        print(f"Error: {e}")
    
    print("\n" + "=" * 60)
    print("Test 3: Create Minimal Event")
    print("=" * 60)
    try:
        resp = test_minimal_event()
        if resp.status_code == 200:
            created_event_ids.append(resp.json()["event"]["id"])
    except Exception as e:
        print(f"Error: {e}")
    
    # LIST EVENTS
    print("\n" + "=" * 60)
    print("Test 4: List All Events")
    print("=" * 60)
    try:
        test_list_events()
    except Exception as e:
        print(f"Error: {e}")
    
    # UPDATE TESTS
    if len(created_event_ids) >= 1:
        print("\n" + "=" * 60)
        print("Test 5: Full Update of Event")
        print("=" * 60)
        try:
            test_update_event(created_event_ids[0])
        except Exception as e:
            print(f"Error: {e}")
    
    if len(created_event_ids) >= 2:
        print("\n" + "=" * 60)
        print("Test 6: Partial Update (Summary Only)")
        print("=" * 60)
        try:
            test_partial_update(created_event_ids[1])
        except Exception as e:
            print(f"Error: {e}")
    
    if len(created_event_ids) >= 3:
        print("\n" + "=" * 60)
        print("Test 7: Update with Timezone")
        print("=" * 60)
        try:
            test_update_with_timezone(created_event_ids[2])
        except Exception as e:
            print(f"Error: {e}")
    
    # ERROR HANDLING TESTS
    print("\n" + "=" * 60)
    print("Test 8: Update Non-Existent Event (Should Fail)")
    print("=" * 60)
    try:
        test_update_nonexistent_event()
    except Exception as e:
        print(f"Error: {e}")
    
    # DELETE TESTS
    print("\n" + "=" * 60)
    print("Test 9: Delete Non-Existent Event (Should Fail)")
    print("=" * 60)
    try:
        test_delete_nonexistent_event()
    except Exception as e:
        print(f"Error: {e}")
    
    if len(created_event_ids) >= 1:
        print("\n" + "=" * 60)
        print(f"Test 10: Delete Event {created_event_ids[0]}")
        print("=" * 60)
        try:
            test_delete_event(created_event_ids[0])
        except Exception as e:
            print(f"Error: {e}")
    
    # LIST EVENTS AFTER DELETION
    print("\n" + "=" * 60)
    print("Test 11: List Events After Deletion")
    print("=" * 60)
    try:
        test_list_events()
    except Exception as e:
        print(f"Error: {e}")
    
    # CLEANUP: Delete remaining test events
    print("\n" + "=" * 60)
    print("Cleanup: Deleting Remaining Test Events")
    print("=" * 60)
    for event_id in created_event_ids[1:]:  # Skip first one, already deleted
        try:
            print(f"Deleting {event_id}...")
            test_delete_event(event_id)
        except Exception as e:
            print(f"Error deleting {event_id}: {e}")
    
    print("\n" + "=" * 60)
    print("All tests completed!")
    print("=" * 60)