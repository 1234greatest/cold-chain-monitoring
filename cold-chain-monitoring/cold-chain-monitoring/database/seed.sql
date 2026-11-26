-- Sample fleet (Harare, Zimbabwe). vehicle_status rows are created by a trigger.
INSERT INTO vehicles (vehicle_id, registration_number, driver_name, vehicle_type) VALUES
    ('VH001', 'AAB1234', 'John Moyo',       'Refrigerated Truck - Vaccines'),
    ('VH002', 'AAB5678', 'Peter Banda',     'Refrigerated Van - Dairy'),
    ('VH003', 'AAB9012', 'Daniel Ndlovu',   'Refrigerated Truck - Medicines'),
    ('VH004', 'AAB3456', 'James Dube',      'Freezer Truck - Meat'),
    ('VH005', 'AAB7890', 'Michael Sibanda', 'Freezer Van - Frozen Foods')
ON CONFLICT (vehicle_id) DO NOTHING;
