from frappe.custom.doctype.custom_field.custom_field import create_custom_fields


def execute():
	"""Add custom selfie field to Employee Checkin doctype"""
	custom_fields = {
		"Employee Checkin": [
			{
				"fieldname": "custom_selfie",
				"fieldtype": "Attach Image",
				"label": "Selfie",
				"insert_after": "geolocation",
				"read_only": 0,
				"no_copy": 1,
				"print_hide": 0,
			},
		],
	}

	create_custom_fields(custom_fields, ignore_validate=True)


