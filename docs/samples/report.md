# anaksor 0.3.0 on synthetic documents

Made-up documents (tools/synthetic.py), read with `OCR(regions=True)`, detection scales [1.0], then `anaksor.fields.extract`. A cell: checks passed, and in brackets the documents with every check right.

| Kind | clean | scan | photo | low | glare |
|---|---|---|---|---|---|
| passport | 100% (5/5) | 100% (5/5) | 100% (5/5) | 94% (3/5) | 100% (5/5) |
| id_card | 95% (1/5) | 100% (5/5) | 100% (5/5) | 98% (3/5) | 95% (1/5) |
| form | 98% (3/5) | 100% (5/5) | 100% (5/5) | 100% (5/5) | 98% (3/5) |
| table | 100% (5/5) | 100% (5/5) | 100% (5/5) | 99% (3/5) | 100% (5/5) |
| formula | 100% (5/5) | 100% (5/5) | 100% (5/5) | 100% (5/5) | 100% (5/5) |
| document | 98% (4/5) | 100% (5/5) | 95% (3/5) | 100% (5/5) | 98% (4/5) |

## passport: right per field

| Check | clean | scan | photo | low | glare |
|---|---|---|---|---|---|
| kind | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 |
| mrz valid | 5/5 | 5/5 | 5/5 | 4/5 | 5/5 |
| field document_code | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 |
| field issuing_country | 5/5 | 5/5 | 5/5 | 4/5 | 5/5 |
| field document_number | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 |
| field surname | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 |
| field given_names | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 |
| field nationality | 5/5 | 5/5 | 5/5 | 4/5 | 5/5 |
| field birth_date | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 |
| field sex | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 |
| field expiry_date | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 |
| field issue_date | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 |
| field place_of_birth | 5/5 | 5/5 | 5/5 | 4/5 | 5/5 |

## id_card: right per field

| Check | clean | scan | photo | low | glare |
|---|---|---|---|---|---|
| kind | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 |
| mrz valid | 3/5 | 5/5 | 5/5 | 3/5 | 3/5 |
| field document_code | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 |
| field issuing_country | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 |
| field document_number | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 |
| field name | 3/5 | 5/5 | 5/5 | 5/5 | 3/5 |
| field name_latin | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 |
| field surname | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 |
| field given_names | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 |
| field nationality | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 |
| field birth_date | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 |
| field sex | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 |
| field height_cm | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 |
| field place_of_birth | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 |
| field address | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 |
| field issue_date | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 |
| field expiry_date | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 |

## Failures

- passport-0 / low: mrz valid: None
- passport-0 / low: field issuing_country: 'UTC' (want 'UTO')
- passport-0 / low: field nationality: 'UTOPIAN' (want 'UTO')
- passport-4 / low: field place_of_birth: 'TAKEC' (want 'TAKEO')
- id_card-0 / clean: field name: 'លឺ សុខា' (want 'លី សុខា')
- id_card-0 / glare: field name: 'លឺ សុខា' (want 'លី សុខា')
- id_card-1 / clean: mrz valid: {'number': True, 'birth_date': True, 'expiry_date': True, 'composite': None}
- id_card-1 / low: mrz valid: {'number': True, 'birth_date': True, 'expiry_date': True, 'composite': None}
- id_card-1 / glare: mrz valid: {'number': True, 'birth_date': True, 'expiry_date': True, 'composite': None}
- id_card-2 / clean: mrz valid: {'number': True, 'birth_date': True, 'expiry_date': True, 'composite': None}
- id_card-2 / low: mrz valid: {'number': True, 'birth_date': True, 'expiry_date': True, 'composite': None}
- id_card-2 / glare: mrz valid: {'number': True, 'birth_date': True, 'expiry_date': True, 'composite': None}
- id_card-3 / clean: field name: 'លី ដារ' (want 'លី ដារា')
- id_card-3 / glare: field name: 'លឺ ដារ' (want 'លី ដារា')
- form-2 / clean: pair ឈ្មោះអ្នកទាក់ទង: 'កែវ សុភ' (want 'កែវ សុភា')
- form-2 / glare: pair ឈ្មោះអ្នកទាក់ទង: 'កែវ សុភ' (want 'កែវ សុភា')
- form-3 / clean: pair ប្រាក់ចំណូលប្រចាំខែ: '80០ ដុល្លា' (want '8០០ ដុល្លារ')
- form-3 / glare: pair ប្រាក់ចំណូលប្រចាំខែ: '80០ ដុល្លា' (want '8០០ ដុល្លារ')
- table-0 / low: cell 4,0: '' (want '៤')
- table-1 / low: cell 3,2: '' (want '៣')
- document-0 / clean: heading ជំពូកទី ១ បទប្បញ្ញត្តិទូទៅ: level None (want 1)
- document-1 / photo: heading សេចក្តីណែនាំស្តីពីការគ្រប់គ្រងឯកសារ: level None (want 0)
- document-3 / photo: heading ជំពូកទី ១ បទប្បញ្ញត្តិទូទៅ: level None (want 1)
- document-3 / glare: heading ជំពូកទី ១ បទប្បញ្ញត្តិទូទៅ: level None (want 1)
