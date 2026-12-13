# Sample results

Made-up documents from `tools/synthetic.py` (every person, number and place invented; the
issuing state is the test state UTO; every page marked SPECIMEN), each read with
`anaksor.OCR(regions=True)` and `anaksor.fields.extract`.

![Passport](../images/fields-passport.jpg)
![ID card](../images/fields-id_card.jpg)
![Form](../images/fields-form.jpg)
![Invoice](../images/fields-table.jpg)
![Formulas](../images/fields-formula.jpg)
![Document](../images/fields-document.jpg)

| Document | Pages | Result |
|---|---|---|
| Passport (TD3) | `passport-0-page.*.jpg` | `passport-0.*.json` |
| ID card, front and back (TD1) | `id_card-0-front.*.jpg`, `id_card-0-back.*.jpg` | `id_card-0.*.json` |
| Form in three sections | `form-0-page.*.jpg` | `form-0.*.json` |
| Invoice table | `table-0-page.*.jpg` | `table-0.*.json` |
| Formula page | `formula-0-page.*.jpg` | `formula-0.*.json` |
| Two-page document | `document-0-p1.*.jpg`, `document-0-p2.*.jpg` | `document-0.*.json` |

`clean` is the page as made, `photo` the same page photographed on a desk (perspective, uneven
light, blur, noise, JPEG). The images here are scaled down; the results were read from the full
size. [`report.md`](report.md) scores 30 documents in five conditions, check by check.
