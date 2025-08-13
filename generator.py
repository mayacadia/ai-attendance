
import pandas as pd
from datetime import datetime, timedelta, time
import random

# Employee master data
employee_data = [
    {"EmployeeID": 101, "EmployeeName": "Alice Smith",   "Rate": 1000, "Address": "123 Main St"},
    {"EmployeeID": 102, "EmployeeName": "Bob Johnson",    "Rate": 1500, "Address": "456 Oak Ave"},
    {"EmployeeID": 103, "EmployeeName": "Charlie Lee",    "Rate": 2000, "Address": "789 Pine Rd"},
    {"EmployeeID": 104, "EmployeeName": "Diana King",     "Rate": 2500, "Address": "321 Maple Dr"},
    {"EmployeeID": 105, "EmployeeName": "Ethan Brown",    "Rate": 3000, "Address": "654 Cedar Ln"},
    {"EmployeeID": 106, "EmployeeName": "Fiona Clark",    "Rate": 1000, "Address": "987 Birch St"},
    {"EmployeeID": 107, "EmployeeName": "George Miller",  "Rate": 1500, "Address": "246 Spruce Ct"},
    {"EmployeeID": 108, "EmployeeName": "Hannah Davis",   "Rate": 2000, "Address": "135 Elm St"},
    {"EmployeeID": 109, "EmployeeName": "Ian Wilson",     "Rate": 2500, "Address": "864 Willow Ave"},
    {"EmployeeID": 110, "EmployeeName": "Julia Moore",    "Rate": 3000, "Address": "753 Aspen Blvd"},
]

department = "DEV-OJT"
start_date = datetime(2025, 8, 1)
end_date = datetime(2025, 8, 31)
num_days = (end_date - start_date).days + 1

rows = []



# Track per-employee shift history
emp_shift_state = {}  # True = night, False = day

for emp in employee_data:
    emp_id = emp["EmployeeID"]
    is_night_shift = random.random() < 0.5
    emp_shift_state[emp_id] = is_night_shift
    day_offset = 0

    while day_offset < num_days:
        shift_duration = random.choice([7, 14])
        
        # 10% chance to simulate mid-week shift switch
        if random.random() < 0.1:
            is_night_shift = not is_night_shift

        for shift_day in range(shift_duration):
            if day_offset >= num_days:
                break

            work_date = start_date + timedelta(days=day_offset)

            # === Baseline in/out ===
            if is_night_shift:
                base_in = datetime.combine(work_date, time(20, 0))
                base_out = base_in + timedelta(hours=9)
            else:
                base_in = datetime.combine(work_date, time(8, 0))
                base_out = base_in + timedelta(hours=9)

            # === Random behavior injections ===
            is_late = random.random() < 0.12
            is_overtime = random.random() < 0.12
            is_fake_shift = random.random() < 0.08  # Appears like shift switched but isn't

            time_in = base_in + timedelta(minutes=random.randint(-5, 5))
            time_out = base_out + timedelta(minutes=random.randint(-10, 10))

            if is_late:
                # If faking a shift, come in VERY late (day shift arriving at 7pm etc.)
                if is_fake_shift:
                    if is_night_shift:
                        time_in = datetime.combine(work_date, time(9, 0)) + timedelta(minutes=random.randint(15, 60))  # Looks like day shift
                    else:
                        time_in = datetime.combine(work_date, time(21, 0)) + timedelta(minutes=random.randint(15, 60))  # Looks like night
                else:
                    time_in += timedelta(minutes=random.randint(15, 60))

            if is_overtime:
                time_out += timedelta(minutes=random.randint(30, 120))

            rows.append({
                "Employee ID": emp["EmployeeID"],
                "Employee Name": emp["EmployeeName"],
                "Rate": emp["Rate"],
                "Department": department,
                "Address": emp["Address"],
                "Date": work_date.strftime('%Y-%m-%d'),
                "First In":  time_in.time(),
                "First Out": time_out.time(),
                "Is Night Shift": is_night_shift,
                "Faked Shift Pattern": is_fake_shift
            })

            day_offset += 1


# Save to Excel
df = pd.DataFrame(rows)
df.to_excel("attendance.xlsx", index=False)
print(f"✅ attendance.xlsx created with {len(rows)} rows for August 2025.")
