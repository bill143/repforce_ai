Logic Blueprint: The "Double-Check" Sync



This pseudocode follows the "Remote Wins with Local Merge" strategy, which is the industry standard for enterprise field apps.



1\. Mobile-Side: Preparing the Payload

Before the app attempts to "talk" to the server, it must gather everything that happened while the rep was in the field.



FUNCTION PrepareSyncPayload():

&#x20;   # Find all records modified since the last successful sync

&#x20;   local\_changes = DB.Query("SELECT \* FROM sync\_audit WHERE synced\_at IS NULL")

&#x20;   

&#x20;   IF local\_changes.is\_empty():

&#x20;       EXIT  # Nothing to sync



&#x20;   payload = {

&#x20;       "device\_id": DEVICE.get\_uuid(),

&#x20;       "last\_sync\_token": KEYCHAIN.get("last\_token"),

&#x20;       "operations": \[]

&#x20;   }



&#x20;   FOR record IN local\_changes:

&#x20;       payload.operations.append({

&#x20;           "table": record.table\_name,

&#x20;           "action": record.action\_type,

&#x20;           "data": DB.Query("SELECT \* FROM " + record.table\_name + " WHERE id = " + record.record\_id),

&#x20;           "client\_timestamp": record.created\_at

&#x20;       })

&#x20;   

&#x20;   RETURN payload





2\. Server-Side: Processing \& Conflict Resolution

When the server receives the payload, it must decide: Is this data fresh or stale?





FUNCTION ProcessIncomingSync(payload):

&#x20;   START TRANSACTION

&#x20;   

&#x20;   FOR op IN payload.operations:

&#x20;       # Check if the record has been updated by an Admin in the office since the rep was last online

&#x20;       server\_record = DB.Table(op.table).Find(op.data.id)

&#x20;       

&#x20;       IF server\_record.updated\_at > payload.last\_sync\_token:

&#x20;           # CONFLICT DETECTED

&#x20;           IF op.table == "orders":

&#x20;               # Strategy: Orders are usually additive. Keep both.

&#x20;               DB.Table(op.table).Insert(op.data)

&#x20;           ELSE:

&#x20;               # Strategy: Log conflict for manual review and keep Server version

&#x20;               LogConflict(op.data, server\_record)

&#x20;       ELSE:

&#x20;           # NO CONFLICT: Standard update

&#x20;           IF op.action == "INSERT":

&#x20;               DB.Table(op.table).Insert(op.data)

&#x20;           ELSE IF op.action == "UPDATE":

&#x20;               DB.Table(op.table).Update(op.data)



&#x20;   # Generate new token for the rep to mark this point in time

&#x20;   new\_token = GenerateTimestampToken()

&#x20;   COMMIT TRANSACTION

&#x20;   

&#x20;   RETURN { "status": "success", "new\_sync\_token": new\_token }





3\. The "Perfect Store" Logic (Business Logic)

This is the specific logic Repforce uses to ensure a rep is actually doing their job.





FUNCTION ValidateVisit(check\_in\_data):

&#x20;   # 1. Geofence Check

&#x20;   distance = CalculateDistance(check\_in\_data.gps, customer.gps)

&#x20;   IF distance > 50: # meters

&#x20;       MarkVisit(visit\_id, status="Invalid\_Location\_Warning")

&#x20;   

&#x20;   # 2. Time Requirement

&#x20;   # Reps must spend at least 10 minutes at a store for it to count as a 'Quality Visit'

&#x20;   IF (check\_out\_time - check\_in\_time) < 10\_minutes:

&#x20;       FlagForManagerReview(visit\_id, reason="Duration\_Too\_Short")

















