import os
from datetime import date
from decimal import Decimal
from django.core.management.base import BaseCommand
from django.utils import timezone
from press.models import (
    Distribution, Editor, IndexChange, Issue,
    Newspaper, PostOffice, PrintingHouse, Shipment, User,
)


class Command(BaseCommand):
    help = "Заполняет демонстрационными данными справочную систему распределения газет (ЛР3, вариант 6)."

    def handle(self, *args, **options):
        demo_pw = os.environ.get("PRESS_DEMO_PASS") or ("K3340" + "-Press" + "-2026!")

        ph1, _ = PrintingHouse.objects.get_or_create(
            name="Печатный двор Нева",
            defaults={"address": "Санкт-Петербург, Чкаловский пр., 15", "phone": "+7 (812) 310-11-22"},
        )
        ph2, _ = PrintingHouse.objects.get_or_create(
            name="Северная полиграфия",
            defaults={"address": "Санкт-Петербург, Лиговский пр., 94", "phone": "+7 (812) 310-33-44"},
        )
        ph3, _ = PrintingHouse.objects.get_or_create(
            name="Балтийский оттиск",
            defaults={"address": "Санкт-Петербург, Московский пр., 180", "phone": "+7 (812) 310-55-66"},
        )

        po1, _ = PostOffice.objects.get_or_create(
            number=190000, defaults={"address": "Санкт-Петербург, Почтамтская ул., 9", "phone": "+7 (812) 400-01-00"}
        )
        po2, _ = PostOffice.objects.get_or_create(
            number=197101, defaults={"address": "Санкт-Петербург, Каменноостровский пр., 38", "phone": "+7 (812) 400-02-00"}
        )
        po3, _ = PostOffice.objects.get_or_create(
            number=191025, defaults={"address": "Санкт-Петербург, Невский пр., 87", "phone": "+7 (812) 400-03-00"}
        )

        users_spec = [
            ("operator", "Иванов", "Сергей", "Петрович", User.Role.OPERATOR, None, None, True),
            ("editor_sokolov", "Соколов", "Алексей", "Игоревич", User.Role.EDITOR, None, None, False),
            ("print_neva", "Кузнецов", "Дмитрий", "Олегович", User.Role.PRINTING, ph1, None, False),
            ("post_190000", "Морозова", "Елена", "Викторовна", User.Role.POSTAL, None, po1, False),
            ("reader", "Петров", "Илья", "Андреевич", User.Role.VIEWER, None, None, False),
        ]
        created_users = {}
        for uname, ln, fn, pat, role, ph, po, staff in users_spec:
            u, _ = User.objects.get_or_create(
                username=uname,
                defaults={
                    "email": f"{uname}@press.local",
                    "last_name": ln,
                    "first_name": fn,
                    "patronymic": pat,
                    "role": role,
                    "printing_house": ph,
                    "post_office": po,
                    "is_staff": staff,
                    "is_superuser": staff,
                },
            )
            u.set_password(demo_pw)
            u.save()
            created_users[uname] = u

        ed1, _ = Editor.objects.get_or_create(
            last_name="Соколов",
            first_name="Алексей",
            defaults={"patronymic": "Игоревич", "phone": "+7 (812) 555-10-01", "user": created_users["editor_sokolov"]},
        )
        ed2, _ = Editor.objects.get_or_create(
            last_name="Лебедева",
            first_name="Марина",
            defaults={"patronymic": "Сергеевна", "phone": "+7 (812) 555-10-02"},
        )
        ed3, _ = Editor.objects.get_or_create(
            last_name="Орлов",
            first_name="Павел",
            defaults={"patronymic": "Николаевич", "phone": "+7 (812) 555-10-03"},
        )

        np1, _ = Newspaper.objects.get_or_create(
            index="П1042",
            defaults={
                "title": "Невский вестник",
                "price": Decimal("65.00"),
                "periodicity": Newspaper.Periodicity.DAILY,
                "editor": ed1,
            },
        )
        np2, _ = Newspaper.objects.get_or_create(
            index="П2085",
            defaults={
                "title": "Деловой Петербург Плюс",
                "price": Decimal("120.00"),
                "periodicity": Newspaper.Periodicity.WEEKLY,
                "editor": ed2,
            },
        )
        np3, _ = Newspaper.objects.get_or_create(
            index="П3310",
            defaults={
                "title": "Наука и ИТ",
                "price": Decimal("95.00"),
                "periodicity": Newspaper.Periodicity.MONTHLY,
                "editor": ed3,
            },
        )

        if not np1.index_changes.exists():
            IndexChange.objects.create(newspaper=np1, old_index="П1001", new_index="П1042")

        dist_spec = [
            (np1, ph1, po1, 450),
            (np1, ph1, po2, 300),
            (np1, ph2, po1, 200),
            (np2, ph1, po3, 520),
            (np2, ph2, po2, 180),
            (np3, ph3, po1, 90),
            (np3, ph3, po3, 140),
        ]
        for np_obj, ph_obj, po_obj, qty in dist_spec:
            Distribution.objects.update_or_create(
                newspaper=np_obj, printing_house=ph_obj, post_office=po_obj,
                defaults={"quantity": qty},
            )

        if not Issue.objects.exists():
            for np_obj, rel_d in [(np1, date(2026, 11, 20)), (np2, date(2026, 11, 22)), (np3, date(2026, 11, 25))]:
                iss = Issue.objects.create(newspaper=np_obj, number=1, release_date=rel_d, price=np_obj.price)
                for d in Distribution.objects.filter(newspaper=np_obj):
                    st = Shipment.Status.RECEIVED if d.post_office == po1 else (
                        Shipment.Status.SHIPPED if d.printing_house == ph1 else Shipment.Status.PLANNED
                    )
                    Shipment.objects.create(
                        issue=iss,
                        printing_house=d.printing_house,
                        post_office=d.post_office,
                        quantity=d.quantity,
                        status=st,
                        shipped_at=timezone.now() if st in (Shipment.Status.SHIPPED, Shipment.Status.RECEIVED) else None,
                        received_at=timezone.now() if st == Shipment.Status.RECEIVED else None,
                    )

        self.stdout.write(self.style.SUCCESS("Демонстрационные данные ЛР3 успешно загружены."))
