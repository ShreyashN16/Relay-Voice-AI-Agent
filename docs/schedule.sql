SELECT t.name AS technician, s.day,
 CASE s.slot WHEN 0 THEN '09:00-11:00' WHEN 1 THEN '11:00-13:00'
 WHEN 2 THEN '14:00-16:00' ELSE '16:00-18:00' END AS window_ist,
 v.id, c.name AS customer, v.appliance, v.reason
FROM schedule s JOIN technicians t ON t.id=s.tech
JOIN visits v ON v.id=s.visit JOIN customers c ON c.id=v.id
WHERE s.day=(CURRENT_TIMESTAMP AT TIME ZONE 'Asia/Kolkata')::date+1
AND v.status IN ('Confirmed','Rescheduled')
ORDER BY t.id,s.slot;
