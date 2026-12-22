from flask_login import UserMixin
from sqlalchemy import event, text
from sqlalchemy.orm import object_session
from app.extensions import db
from datetime import datetime, timedelta
from app.timeutil import utc_now
from app.tax import calc_tax, split_tax, line_value

# Har table me "kab banaya" (created_at) khud bhar jaata hai — UTC me; screen par IST me dikhta hai (app/timeutil.py).
# nullable=True kyunki purani rows ka time kisi ko nahi pata — unme khaali rehta hai, jhoothi value nahi bharte.
class CreatedAtMixin:
    created_at = db.Column(db.DateTime, default=utc_now, nullable=True)


class Unit(CreatedAtMixin, db.Model):
    #Table name SQL me "units" hoga
    __tablename__ = "units"

    id = db.Column(db.Integer, primary_key=True)
    code = db.Column(db.String(10), unique=True, nullable=False)
    name = db.Column(db.String(100), nullable=False)
    is_base_unit = db.Column(db.Boolean, default=False, nullable=False)
    # Unit me decimal allow hai ya sirf whole numbers (jaise KG = True, PCS/BOX = False)
    allow_decimal = db.Column(db.Boolean, default=True, server_default="1", nullable=False)
    #soft-delete : True : In Use, False : Stopped (hard delete nahi)
    is_active = db.Column(db.Boolean, default=True, nullable=False)
    is_deleted = db.Column(db.Boolean, default=False, nullable=False)

class ProductionLine(CreatedAtMixin, db.Model):
    # Production Line (Line 1, Line 2 ...): 8 stages ka poora set + apni machines + daily capacity (KG/din). Client change #1.
    # Machine sirf ek line me hoti hai (machines.line_id). Order ko line dena queue -> process ke time hoga.
    __tablename__ = "production_lines"

    id = db.Column(db.Integer, primary_key=True)
    code = db.Column(db.String(20), unique=True, nullable=False)
    name = db.Column(db.String(100), nullable=False)
    daily_capacity_kg = db.Column(db.Float, nullable=False)
    handler = db.Column(db.String(100), nullable=True)
    is_active = db.Column(db.Boolean, default=True, nullable=False)
    is_deleted = db.Column(db.Boolean, default=False, nullable=False)

    @property
    def active_machines(self):
        # Is line ki machines jo list se hati nahi (retired bhi dikhti hain, delete hui nahi)
        return [m for m in self.machines if not m.is_deleted]


class Machines(CreatedAtMixin, db.Model):
    __tablename__ = "machines"

    id = db.Column(db.Integer, primary_key=True)
    code = db.Column(db.String(20), unique=True, nullable=False)
    name = db.Column(db.String(100), nullable=False)
    work_stage_id = db.Column(db.Integer, db.ForeignKey("work_stage.id"), nullable=False)
    work_stage = db.relationship("WorkStage")
    # Machine kis production line ki hai (ek hi line). Khaali = abhi kisi line me nahi lagi.
    line_id = db.Column(db.Integer, db.ForeignKey("production_lines.id"), nullable=True)
    line = db.relationship("ProductionLine", foreign_keys=[line_id], backref="machines")
    # Purana text capacity ("500 units/hr") — dikhane ke liye bacha hai. Hisaab ab neeche ke numbers se hota hai.
    capacity = db.Column(db.String(50), nullable=True)
    # Numeric capacity: ek ghante me kitna bana sakti hai (unit Unit Master se, jaise KG) aur din me kitne ghante chalti hai.
    # Production Order ka plan (kitne ghante / din lagenge) isi se nikalta hai.
    capacity_per_hour = db.Column(db.Float, nullable=True)
    capacity_unit_id = db.Column(db.Integer, db.ForeignKey("units.id"), nullable=True)
    capacity_unit = db.relationship("Unit", foreign_keys=[capacity_unit_id])
    hours_per_day = db.Column(db.Float, default=8, server_default="8", nullable=False)
    # C8a: batch machine (furnace / mixer: Work stage me "Batch stage" tick) ke liye: ek melt me kitna (capacity_unit me, jaise KG) aur ek batch me kitne ghante.
    # Per-hour rate (capacity_per_hour) tab apne aap = batch_capacity_kg / hours_per_batch — isliye scheduler ko kuch badalna nahi padta.
    batch_capacity_kg = db.Column(db.Float, nullable=True)
    hours_per_batch = db.Column(db.Float, nullable=True)
    installed_date = db.Column(db.Date, nullable=True)
    status = db.Column(db.String(20), default="active", nullable=False)
    is_deleted = db.Column(db.Boolean, default=False, nullable=False)

    @property
    def capacity_text(self):
        # Screen par: "120 KG/hr · 8 h/day". Numeric nahi bhara to purana text. Batch machine: "500 KG per batch · 5 h per batch · 8 h/day"
        if self.batch_capacity_kg and self.hours_per_batch:
            unit = self.capacity_unit.code if self.capacity_unit else ""
            return f"{self.batch_capacity_kg:g} {unit} per batch · {self.hours_per_batch:g} h per batch · {self.hours_per_day:g} h/day"
        if self.capacity_per_hour:
            unit = self.capacity_unit.code if self.capacity_unit else ""
            return f"{self.capacity_per_hour:g} {unit}/hr · {self.hours_per_day:g} h/day"
        return self.capacity or "—"

    @property
    def daily_capacity(self):
        # Ek din me kitna (capacity per hour x ghante); numeric na ho to None
        if not self.capacity_per_hour:
            return None
        return round(self.capacity_per_hour * (self.hours_per_day or 0), 4)

class WorkStage(CreatedAtMixin, db.Model):
    __tablename__="work_stage"

    id = db.Column(db.Integer, primary_key=True)
    code = db.Column(db.String(20), unique=True, nullable=False) 
    name = db.Column(db.String(100), nullable=False)
    #  Chhota number = pehle stage (cutting=10, soldering=20...)
    sort_order = db.Column(db.Integer, default=0, nullable=False)
    is_active = db.Column(db.Boolean, default=True, nullable=False)
    is_deleted = db.Column(db.Boolean, default=False, nullable=False)
    # Batch stage (jaise Melting / furnace): order ek saath nahi, machine ki capacity ke hisaab se lots me jaata hai (client change #6)
    is_batch = db.Column(db.Boolean, default=False, server_default=db.false(), nullable=False)
    # Is stage ke baad Lab QC + Test Certificate (TC) zaroori: TC upload hue bina agla stage start nahi hota (client change #7)
    requires_lab_qc = db.Column(db.Boolean, default=False, server_default=db.false(), nullable=False)
    # Is stage (jaise Melting) ka scrap abhi nahi likhte: kadhai khali hone par agle stage (Ingot Casting) ke complete par likhte hain (client change #8)
    scrap_after_next = db.Column(db.Boolean, default=False, server_default=db.false(), nullable=False)
    # Ingot Casting jaisa stage (client meeting 2, #13): scrap likhne ki jagah operator "kitne lattha (billet) bane" likhta hai;
    # scrap = aaya maal - (lattha x billet_weight) apne aap. billet_weight (KG) yahin ek baar saved rehta hai, complete form me badal sakte hain.
    is_billet_stage = db.Column(db.Boolean, default=False, server_default=db.false(), nullable=False)
    billet_weight = db.Column(db.Float, nullable=True)
    # Is stage me scrap hota hi nahi (Extrusion, Wire Drawing): complete form me scrap box nahi aata, scrap hamesha 0
    no_scrap = db.Column(db.Boolean, default=False, server_default=db.false(), nullable=False)
    # C15: is stage (Spooling) par maal ki ginti PCS me ho jaati hai (spool = pieces). Iske baad ke stages (Testing, Packing) PCS me chalte hain,
    # KG sirf reference. Sirf PCS wale product me lagu; KG product (jaise Flux) me kuch nahi badalta.
    counts_pcs = db.Column(db.Boolean, default=False, server_default=db.false(), nullable=False)
    # C12: is stage (Melting) ke complete hone ke baad agla stage (Ingot Casting) itni minute ke andar shuru hona chahiye, warna garam maal thanda hota hai.
    # Khaali = koi limit nahi. Limit paar ho to agla stage Start karte waqt wajah likhni padti hai (stage notes me jaati hai).
    max_wait_minutes = db.Column(db.Integer, nullable=True)

class RmCategories(CreatedAtMixin, db.Model):
    __tablename__='rm_categories'

    id = db.Column(db.Integer, primary_key=True)
    code = db.Column(db.String(20), unique=True, nullable=False)
    name = db.Column(db.String(100), nullable=False)
    description = db.Column(db.String(255), nullable=False)
    is_active = db.Column(db.Boolean, default=True, nullable=False)
    is_deleted = db.Column(db.Boolean, default=False, nullable=False)

class RawMaterial(CreatedAtMixin, db.Model):
    __tablename__ = "raw_materials"

    id = db.Column(db.Integer, primary_key=True)
    code = db.Column(db.String(20), unique=True, nullable=False)
    name = db.Column(db.String(100), nullable=False)
    description = db.Column(db.String(255), nullable=True)

    # FKs - From Dropdown 
    category_id = db.Column(db.Integer, db.ForeignKey('rm_categories.id'), nullable=False)
    base_unit_id = db.Column(db.Integer, db.ForeignKey('units.id'), nullable=False)
    alt_unit_id = db.Column(db.Integer, db.ForeignKey('units.id'), nullable=True)
    tax_rate_id = db.Column(db.Integer, db.ForeignKey("tax_rates.id"), nullable=True)

    category = db.relationship("RmCategories", foreign_keys=[category_id])
    base_unit = db.relationship("Unit", foreign_keys=[base_unit_id])
    alt_unit = db.relationship("Unit", foreign_keys=[alt_unit_id])
    tax_rate = db.relationship("TaxRate", foreign_keys=[tax_rate_id])

    # Recipe form ke dropdown ke liye — dono optional, default off
    is_base_metal = db.Column(db.Boolean, default=False, nullable=False)
    is_core_flux = db.Column(db.Boolean, default=False, nullable=False)
    # Packing material (spool, sleeve, box): product ke "Packing Material" section ke dropdown ke liye (client change #2, 2026-10-26)
    is_packing = db.Column(db.Boolean, default=False, nullable=False)

    conversion_note = db.Column(db.String(100), nullable=True)
    reorder_level = db.Column(db.Integer, nullable=True)
    min_stock = db.Column(db.Integer, nullable=True)
    max_stock = db.Column(db.Integer, nullable=True)
    hsn_code = db.Column(db.String(8), nullable=True)

    valuation_method = db.Column(db.String(20), default='fifo', nullable=False)

    is_active = db.Column(db.Boolean, default=True, nullable=False)
    is_deleted = db.Column(db.Boolean, default=False, nullable=False)

class TaxRate(CreatedAtMixin, db.Model):
    __tablename__ = 'tax_rates'

    id = db.Column(db.Integer, primary_key=True)
    code = db.Column(db.String(20), unique=True, nullable=False)
    label = db.Column(db.String(100), nullable=False)
    rate_percent = db.Column(db.Float, nullable=False)
    is_active = db.Column(db.Boolean, default=True, nullable=False)
    is_deleted = db.Column(db.Boolean, default=False, nullable=False)
    


class GstRateChange(CreatedAtMixin, db.Model):
    # 3.6: product ka GST "is tareekh se lagu". Koi line na ho to Product master ka rate hi chalta hai.
    # Pehla badlav daalte waqt purana rate bhi ek line (shuru se) ban jaata hai. Hisaab app/accounts/gst_rates.py me.
    __tablename__ = "gst_rate_changes"

    id = db.Column(db.Integer, primary_key=True)
    product_id = db.Column(db.Integer, db.ForeignKey("products.id"), nullable=False, index=True)
    applicable_from = db.Column(db.Date, nullable=False)
    tax_rate_id = db.Column(db.Integer, db.ForeignKey("tax_rates.id"), nullable=False)
    is_deleted = db.Column(db.Boolean, default=False, nullable=False)     # hatane par bhi row rehti hai

    product = db.relationship("Product", foreign_keys=[product_id])
    tax_rate = db.relationship("TaxRate", foreign_keys=[tax_rate_id])


class HsnRate(CreatedAtMixin, db.Model):
    # 3.7: HSN code -> GST rate ki apni list. Product / Raw material form me HSN likhte hi rate isse chunta hai.
    # Hisaab app/accounts/hsn.py me. Code me koi rate likha hua nahi, user bharta hai.
    __tablename__ = "hsn_rates"

    id = db.Column(db.Integer, primary_key=True)
    hsn_code = db.Column(db.String(8), nullable=False, index=True)
    description = db.Column(db.String(100), nullable=True)
    tax_rate_id = db.Column(db.Integer, db.ForeignKey("tax_rates.id"), nullable=False)
    is_deleted = db.Column(db.Boolean, default=False, nullable=False)     # hatane par bhi row rehti hai

    tax_rate = db.relationship("TaxRate", foreign_keys=[tax_rate_id])


class Gstr2bFile(CreatedAtMixin, db.Model):
    # 4.2: GST portal se download ki hui GSTR-2B file (ek mahina = ek chalu file). docs = file ke bill / note,
    # app/accounts/gstr2b.py ke roop me (raqam paise me). Nayi upload par purani is_deleted ho jaati hai, delete nahi.
    __tablename__ = "gstr2b_files"

    id = db.Column(db.Integer, primary_key=True)
    period = db.Column(db.Date, nullable=False, index=True)        # us mahine ki 1 tareekh
    file_name = db.Column(db.String(120), nullable=False)
    docs = db.Column(db.JSON, nullable=False)
    other_count = db.Column(db.Integer, default=0, nullable=False)     # ISD / import jaisi lines jo milaan me nahi
    uploaded_by_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=True)
    is_deleted = db.Column(db.Boolean, default=False, nullable=False)

    uploaded_by = db.relationship("User", foreign_keys=[uploaded_by_id])


class ProductCategories(CreatedAtMixin, db.Model):
    __tablename__ = "product_categories"

    id = db.Column(db.Integer, primary_key=True)
    code = db.Column(db.String(20), unique=True, nullable=False)
    name = db.Column(db.String(100), nullable=False)
    description = db.Column(db.String(255), nullable=True)
    attribute_fields = db.Column(db.JSON, nullable=True)
    # Flat icon ka key (app/icons.py). Is category ke har product ke saath wahi icon dikhta hai (Finished goods, Product master). Khaali = default.
    icon = db.Column(db.String(30), nullable=True)
    is_active = db.Column(db.Boolean, default=True, nullable=False)
    is_deleted = db.Column(db.Boolean, default=False, nullable=False)

class Product(CreatedAtMixin, db.Model):
    __tablename__ = "products"

    id = db.Column(db.Integer, primary_key=True)
    code = db.Column(db.String(20), unique=True, nullable=False )
    name = db.Column(db.String(100), nullable=False)
    description = db.Column(db.String(255), nullable=True)
    attributes = db.Column(db.JSON, nullable=True)

    category_id = db.Column(db.Integer, db.ForeignKey("product_categories.id"), nullable=False)
    base_unit_id = db.Column(db.Integer, db.ForeignKey("units.id"), nullable=False)

    category = db.relationship("ProductCategories", foreign_keys=[category_id])
    base_unit = db.relationship("Unit", foreign_keys=[base_unit_id])

    hsn_code = db.Column(db.String(8), nullable=True)
    tax_rate_id = db.Column(db.Integer, db.ForeignKey("tax_rates.id"), nullable=False)
    tax_rate = db.relationship("TaxRate", foreign_keys=[tax_rate_id])

    # Finished goods ke alert (client change #10): total FG qty min se kam ho to "Below minimum", max se zyada ho to "Overstock". Khaali = alert nahi.
    min_stock = db.Column(db.Integer, nullable=True)
    max_stock = db.Column(db.Integer, nullable=True)

    # 1 piece (spool / roll) ka KG me weight — product ki unit KG na ho tabhi bhari jaati hai (client meeting 2, #4).
    # Order form me ye box nahi aata: qty x unit_weight = KG seedha is se banta hai. Khaali = KG wala product.
    unit_weight = db.Column(db.Float, nullable=True)

    # "Extra % (extra pieces)": is product ka order banta hai to customer qty se itna % zyada PIECES bante hain (planned_qty = customer qty x (1 + extra%)).
    # Scrap / wastage ka cushion ye nahi hai — wo material-wise Spare % se aata hai. Product me ek baar set hota hai (default); Production order form,
    # Finalize aur review me yahi value bhari aati hai, order banate waqt badal sakte hain. 0 = extra nahi. (Column ka naam purana hai: scrap_extra_percent.)
    scrap_extra_percent = db.Column(db.Float, default=0, server_default="0", nullable=False)

    # In-house semi-finished product (jaise Flux): iska output FG me nahi, is Raw Material ke stock me jaata hai, taaki dusre product ki recipe me
    # wo material ban ke issue ho (client meeting 2, #9). Khaali = normal product (output FG me).
    output_rm_id = db.Column(db.Integer, db.ForeignKey("raw_materials.id"), nullable=True)
    output_rm = db.relationship("RawMaterial", foreign_keys=[output_rm_id])

    is_active = db.Column(db.Boolean, default=True, nullable=False)
    is_deleted = db.Column(db.Boolean, default=False, nullable=False)

    @property
    def active_variants(self):
        return [v for v in self.variants if not v.is_deleted]

    @property
    def routing_stage_ids(self):
        # Is product ke default production stages (ids). Order stage master ke sort_order se aata hai.
        return [row.work_stage_id for row in self.routing_stages]

    @property
    def order_packing_items(self):
        # Point 4: Production order me sirf wahi packing material jo abhi chalu stage ka hai (spool -> Spooling). Box jaisa jo "Packing" stage par tha,
        # wo stage ab band hai (packing Dispatch par hoti hai) isliye order me nahi aata; box dispatch ke waqt minus hota hai (app/dispatch/box.py).
        return [k for k in self.packing_items if k.work_stage is None or (k.work_stage.is_active and not k.work_stage.is_deleted)]

class ProductVariant(CreatedAtMixin, db.Model):
    __tablename__ = "product_variants" 

    id = db.Column(db.Integer, primary_key=True)
    product_id = db.Column(db.Integer, db.ForeignKey("products.id"), nullable=False)
    product = db.relationship("Product", foreign_keys=[product_id], backref="variants")

    name = db.Column(db.String(100), nullable=False)
    sku = db.Column(db.String(30), unique=True, nullable=False)
    attributes = db.Column(db.JSON, nullable=True)
    min_selling_price = db.Column(db.Float, nullable=True)

    is_active = db.Column(db.Boolean, default=True, nullable=False)
    is_deleted = db.Column(db.Boolean, default=False, nullable=False)

class VariantRecipeItem(CreatedAtMixin, db.Model):
    __tablename__ = "variant_recipe_items"

    id = db.Column(db.Integer, primary_key=True)
    variant_id = db.Column(db.Integer, db.ForeignKey("product_variants.id"), nullable=True)
    variant = db.relationship("ProductVariant", foreign_keys=[variant_id], backref="recipe_items")

    product_id = db.Column(db.Integer, db.ForeignKey("products.id"), nullable=True)
    product = db.relationship("Product", foreign_keys=[product_id], backref="recipe_items")
    
    raw_material_id = db.Column(db.Integer, db.ForeignKey("raw_materials.id"), nullable=False)
    raw_material = db.relationship("RawMaterial", foreign_keys=[raw_material_id])

    ratio_percent = db.Column(db.Float, nullable=False)
    is_flux = db.Column(db.Boolean, default=False, nullable=False)
    # Ye material kis stage me daalna hai (Flux -> Flux Preparation, Tin / Lead -> Melting). Khaali = kisi khaas stage se bandha nahi.
    work_stage_id = db.Column(db.Integer, db.ForeignKey("work_stage.id"), nullable=True)
    work_stage = db.relationship("WorkStage", foreign_keys=[work_stage_id])
    # Is material ka spare % (wastage ke liye extra, 0-100). Product me ek baar set hota hai; order banate waqt har line par copy hota hai
    spare_percent = db.Column(db.Float, default=0, server_default="0", nullable=False)


class ProductPackingItem(CreatedAtMixin, db.Model):
    # Product ka Packing Material: "har kg_per_pack KG tayyar maal ke liye 1 pack" (1 KG spool -> 1, 20 KG box -> 20).
    # Production order banate waqt ye lines order par copy hoti hain: qty = order KG / kg_per_pack (upar round).
    __tablename__ = "product_packing_items"

    id = db.Column(db.Integer, primary_key=True)
    product_id = db.Column(db.Integer, db.ForeignKey("products.id"), nullable=False)
    product = db.relationship("Product", foreign_keys=[product_id], backref="packing_items")

    raw_material_id = db.Column(db.Integer, db.ForeignKey("raw_materials.id"), nullable=False)
    raw_material = db.relationship("RawMaterial", foreign_keys=[raw_material_id])

    kg_per_pack = db.Column(db.Float, nullable=False)
    # Ye packing material kis stage me lagta hai (spool -> Spooling, box / sleeve -> Packing). Khaali = kisi stage se bandha nahi.
    work_stage_id = db.Column(db.Integer, db.ForeignKey("work_stage.id"), nullable=True)
    work_stage = db.relationship("WorkStage", foreign_keys=[work_stage_id])
    spare_percent = db.Column(db.Float, default=0, server_default="0", nullable=False)       # recipe jaisa: product me ek baar, order line par copy


class Branch(CreatedAtMixin, db.Model):
    __tablename__ = "branches"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    # State ab State Master (states table) se FK hai — hardcoded list se nahi
    state_id = db.Column(db.Integer, db.ForeignKey("states.id"), nullable=False)
    state = db.relationship("State", foreign_keys=[state_id])
    gstin = db.Column(db.String(15), nullable=True)
    is_active = db.Column(db.Boolean, default=True, nullable=False)
    is_deleted = db.Column(db.Boolean, default=False, nullable=False)

class Warehouse(CreatedAtMixin, db.Model):
    __tablename__ = "warehouses"

    id = db.Column(db.Integer, primary_key=True)
    code = db.Column(db.String(20), unique=True, nullable=False)
    name = db.Column(db.String(100), nullable=False)
    warehouse_type = db.Column(db.String(20), nullable=False)

    branch_id = db.Column(db.Integer, db.ForeignKey('branches.id'), nullable=False)
    branch = db.relationship("Branch", foreign_keys=[branch_id])

    location = db.Column(db.String(100), nullable=False)
    is_active = db.Column(db.Boolean, default=True, nullable=False)
    is_deleted = db.Column(db.Boolean, default=False, nullable=False)

class ChartOfAccountsGroup(CreatedAtMixin, db.Model):
    __tablename__ = "chart_of_accounts_groups"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    classification = db.Column(db.String(20), nullable=False)       # ASSET / LIABILITY / EQUITY / INCOME / EXPENSE
    # Accounts A1: group ke andar sub-group (Tally jaisa tree) + system group (Admin hata / badal nahi sakta)
    parent_id = db.Column(db.Integer, db.ForeignKey("chart_of_accounts_groups.id"), nullable=True)
    parent = db.relationship("ChartOfAccountsGroup", remote_side=[id], foreign_keys=[parent_id])
    is_system = db.Column(db.Boolean, default=False, server_default=db.false(), nullable=False)
    # Tally ka "Delete": row database me rehti hai, bas har list se chhup jaati hai (hard delete nahi)
    is_deleted = db.Column(db.Boolean, default=False, server_default=db.false(), nullable=False)

class Ledger(CreatedAtMixin, db.Model):
    __tablename__ = "ledgers"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)

    group_id = db.Column(db.Integer, db.ForeignKey("chart_of_accounts_groups.id"), nullable=False)
    group = db.relationship("ChartOfAccountsGroup", foreign_keys=[group_id])

    # T1e: Numeric(14,2) (paise tak exact; PostgreSQL par asli Decimal). asdecimal=False = code me abhi bhi float milta hai, isliye baaki code nahi badla.
    opening_balance = db.Column(db.Numeric(14, 2, asdecimal=False), default=0, nullable=False)
    opening_balance_type = db.Column(db.String(2), default="Cr", nullable=False)
    gstin = db.Column(db.String(15), nullable=True)
    # Accounts A1: system ledger (Sales, Cash, GST...) ki pehchaan. Party ledger (Customer / Vendor) me ye khali rehta hai.
    system_key = db.Column(db.String(40), unique=True, nullable=True)
    is_system = db.Column(db.Boolean, default=False, server_default=db.false(), nullable=False)
    is_active = db.Column(db.Boolean, default=True, server_default=db.true(), nullable=False)
    # Tally ke ledger screen wali party detail. Address, PAN, bank, mobile pehle se vendors / customers table me hain.
    mailing_name = db.Column(db.String(100), nullable=True)
    country = db.Column(db.String(60), nullable=True)
    pincode = db.Column(db.String(10), nullable=True)
    phone = db.Column(db.String(20), nullable=True)
    gst_reg_type = db.Column(db.String(30), nullable=True)
    place_of_supply = db.Column(db.String(100), nullable=True)
    bill_by_bill = db.Column(db.Boolean, default=True, server_default=db.true(), nullable=False)      # No = Receipt / Payment me bill-wise popup nahi
    credit_days = db.Column(db.Integer, nullable=True)                                                  # bill ki default udhaari ke din

    @property
    def current_balance(self):
        """Ledger ka abhi ka balance — SIRF voucher entries se (Cr plus, Dr minus), Tally ki tarah ek hi source.
        Pehle ye ek alag column tha jo 44 jagah haath se badalta tha (drift ka risk); T1d me hata diya. Read-only: badalna ho to voucher post karo."""
        if self.id is None:
            return 0.0
        cents = entry_cents()
        signed = db.case((VoucherEntry.side == "Cr", cents), else_=-cents)
        total = db.session.query(db.func.coalesce(db.func.sum(signed), 0)).filter(VoucherEntry.ledger_id == self.id).scalar()
        return int(total or 0) / 100

class Vendor(CreatedAtMixin, db.Model):
    __tablename__ = "vendors"

    id = db.Column(db.Integer, primary_key=True)
    code = db.Column(db.String(20), unique=True, nullable=False)
    name = db.Column(db.String(100), nullable=False)

    contact_person = db.Column(db.String(100), nullable=True)
    mobile = db.Column(db.String(15), nullable=True)
    email = db.Column(db.String(100), nullable=True)
    address = db.Column(db.String(255), nullable=True)
    # State ab State Master (states table) se FK hai — hardcoded list se nahi
    state_id = db.Column(db.Integer, db.ForeignKey("states.id"), nullable=False)
    state = db.relationship("State", foreign_keys=[state_id])

    gstin = db.Column(db.String(15), nullable=True)
    pan = db.Column(db.String(10), nullable=True)

    # Payment terms ab Payment Terms Master (payment_terms table) se FK hai — OPTIONAL (nullable)
    payment_terms_id = db.Column(db.Integer, db.ForeignKey("payment_terms.id"), nullable=True)
    payment_terms = db.relationship("PaymentTerm", foreign_keys=[payment_terms_id])

    bank_name = db.Column(db.String(100), nullable=True)
    bank_ifsc = db.Column(db.String(11), nullable=True)
    bank_account = db.Column(db.String(20), nullable=True)

    # Vendor type ab Vendor Type Master (vendor_types table) se FK hai — OPTIONAL (nullable).
    vendor_type_id = db.Column(db.Integer, db.ForeignKey("vendor_types.id"), nullable=True)
    vendor_type = db.relationship("VendorType", foreign_keys=[vendor_type_id])

    ledger_id = db.Column(db.Integer, db.ForeignKey("ledgers.id"), nullable=False)
    ledger = db.relationship("Ledger", foreign_keys=[ledger_id])

    # Order dene se maal aane tak ke din (client change #3: 15-20 din). Material plan "PO kab tak dalo" isi se nikalta hai. Khaali = pata nahi.
    lead_time_days = db.Column(db.Integer, nullable=True)

    # Supplier grade A / B / C (client meeting 2, change 7): Grade A = pasandida (shortlisted) supplier. Khaali = abhi grade nahi diya.
    # 30-day material plan se Draft PO banate waqt Grade A vendors pehle suggest honge.
    grade = db.Column(db.String(1), nullable=True)

    is_active = db.Column(db.Boolean, default=True, nullable=False)
    is_deleted = db.Column(db.Boolean, default=False, nullable=False)


class Customer(CreatedAtMixin, db.Model):
    __tablename__ = "customers"

    id = db.Column(db.Integer, primary_key=True)
    code = db.Column(db.String(20), unique=True, nullable=False)
    name = db.Column(db.String(100), nullable=False)

    contact_person = db.Column(db.String(100), nullable=True)
    mobile = db.Column(db.String(15), nullable=True)
    email = db.Column(db.String(100), nullable=True)
    address = db.Column(db.String(255), nullable=True)
    # State ab State Master (states table) se FK hai — hardcoded list se nahi
    state_id = db.Column(db.Integer, db.ForeignKey("states.id"), nullable=False)
    state = db.relationship("State", foreign_keys=[state_id])
    
    gstin = db.Column(db.String(15), nullable=True)
    pan = db.Column(db.String(10), nullable=True)

    # Payment terms ab Payment Terms Master (payment_terms table) se FK hai — OPTIONAL (nullable)
    payment_terms_id = db.Column(db.Integer, db.ForeignKey("payment_terms.id"), nullable=True)
    payment_terms = db.relationship("PaymentTerm", foreign_keys=[payment_terms_id])
    credit_limit = db.Column(db.Float, nullable=True)

    bank_name = db.Column(db.String(100), nullable=True)
    bank_ifsc = db.Column(db.String(11), nullable=True)
    bank_account = db.Column(db.String(20), nullable=True)

    ledger_id = db.Column(db.Integer, db.ForeignKey("ledgers.id"), nullable=False)
    ledger = db.relationship("Ledger", foreign_keys=[ledger_id])

    is_active = db.Column(db.Boolean, default=True, nullable=False)
    is_deleted = db.Column(db.Boolean, default=False, nullable=False)

class PurchaseOrder(CreatedAtMixin, db.Model):
    __tablename__ = "purchase_orders"

    id = db.Column(db.Integer, primary_key=True)
    po_no = db.Column(db.String(20), unique=True, nullable=False)

    vendor_id = db.Column(db.Integer, db.ForeignKey('vendors.id'), nullable=False)
    vendor = db.relationship("Vendor", foreign_keys=[vendor_id])

    warehouse_id = db.Column(db.Integer, db.ForeignKey('warehouses.id'), nullable=False)
    warehouse = db.relationship("Warehouse", foreign_keys=[warehouse_id])

    po_date = db.Column(db.Date, nullable=False)
    expected_delivery_date = db.Column(db.Date, nullable=True)
    status = db.Column(db.String(20), default="Draft", nullable=False)
    remarks = db.Column(db.String(255), nullable=True)

    # Payment terms ab Payment Terms Master (payment_terms table) se FK hai — OPTIONAL (nullable)
    payment_terms_id = db.Column(db.Integer, db.ForeignKey("payment_terms.id"), nullable=True)
    payment_terms = db.relationship("PaymentTerm", foreign_keys=[payment_terms_id])

    freight = db.Column(db.Float, default=0, nullable=False)
    # Confirm karte waqt vendor ka invoice/bill attach hota hai (§10.5) — sab optional
    vendor_invoice_no = db.Column(db.String(50), nullable=True)
    vendor_invoice_date = db.Column(db.Date, nullable=True)
    vendor_invoice_file = db.Column(db.String(255), nullable=True)

    # Short Close karte waqt reason yahan store hota hai (§10.7) — PO ko manually
    # "aur GRN nahi aayega" mark karna, status "Cancelled" ho jata hai
    short_close_reason = db.Column(db.String(255), nullable=True)

    # W1 "kisne kiya" (U2): login user se apne aap bharta hai; purane rows me NULL (list me "—")
    created_by_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=True)
    created_by = db.relationship("User", foreign_keys="PurchaseOrder.created_by_id")
    confirmed_by_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=True)
    confirmed_by = db.relationship("User", foreign_keys="PurchaseOrder.confirmed_by_id")
    short_closed_by_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=True)
    short_closed_by = db.relationship("User", foreign_keys="PurchaseOrder.short_closed_by_id")

    # F9: nayi PO me GST charges + items ke total par lagta hai (True). Purani PO (jo vendor ko ja chuki) ka total
    # na badle, isliye unme server_default False — wahi purana line-wise GST aur charges bina tax ke.
    gst_on_charges = db.Column(db.Boolean, default=True, server_default=db.false(), nullable=False)

    is_deleted = db.Column(db.Boolean, default=False, nullable=False)

    @property
    def is_inter_state(self):
        # Vendor ka state aur warehouse ki branch ka state alag ho to IGST, warna CGST + SGST
        vendor_state = self.vendor.state if self.vendor else None
        branch = self.warehouse.branch if self.warehouse else None
        branch_state = branch.state if branch else None
        if vendor_state and branch_state and vendor_state.name == branch_state.name:
            return False
        return True

    @property
    def charge_rows(self):
        # Charges ki list (naam, amount, add / minus). Purani PO me alag charge line nahi, sirf freight column tha.
        rows = []
        for charge_line in self.charge_lines:
            rows.append({"name": charge_line.charge.name if charge_line.charge else "Charge",
                         "amount": charge_line.amount, "effect": charge_line.effect})
        if not self.charge_lines and self.freight:
            rows.append({"name": "Freight", "amount": self.freight, "effect": "add"})
        return rows

    @property
    def summary(self):
        # PO ka poora hisaab ek jagah (print, View, docket sab yahi use karte hain) — app/tax.py ke calc_tax se.
        tax_lines = []
        for line in self.lines:
            percent = line.tax_rate.rate_percent if line.tax_rate else 0
            tax_lines.append((line_value(line.ordered_qty or 0, line.rate or 0), percent))
        net = 0
        for row in self.charge_rows:
            net += -row["amount"] if row["effect"] == "minus" else row["amount"]
        net = round(net, 2)

        if self.gst_on_charges:
            result = calc_tax(tax_lines, net)
        else:
            # Purani PO: tax sirf items par, charges bina tax ke upar se jode / ghataye
            result = calc_tax(tax_lines, 0)
            result["charges_net"] = net
            result["grand_total"] = round(result["grand_total"] + net, 2)
        result["cgst"], result["sgst"] = split_tax(result["tax_total"])
        result["inter"] = self.is_inter_state
        result["gst_on_charges"] = bool(self.gst_on_charges)
        result["charge_rows"] = self.charge_rows
        return result

    @property
    def edit_data(self):
        # Confirm panel me "vendor ne kuch badla ho to yahin theek karo" ke liye — lines aur charges ki abhi ki values
        lines = []
        for line in self.lines:
            material = line.raw_material
            lines.append({"id": line.id,
                          "name": (material.code + " — " + material.name) if material else "Item",
                          "unit": line.unit.code if line.unit else "",
                          "qty": line.ordered_qty, "rate": line.rate, "tax_rate_id": line.tax_rate_id})
        charges = []
        for charge_line in self.charge_lines:
            charges.append({"id": charge_line.id,
                            "name": charge_line.charge.name if charge_line.charge else "Charge",
                            "amount": charge_line.amount, "effect": charge_line.effect})
        return {"lines": lines, "charges": charges, "inter": self.is_inter_state}

    @property
    def revision_data(self):
        from app.timeutil import format_ist
        return [{"when": format_ist(revision.created_at), "note": revision.note} for revision in self.revisions]

class PurchaseOrderLine(CreatedAtMixin, db.Model):
    __tablename__ = "purchase_order_lines"

    id = db.Column(db.Integer, primary_key=True)
    po_id = db.Column(db.Integer, db.ForeignKey("purchase_orders.id"), nullable=False)
    po = db.relationship("PurchaseOrder", foreign_keys=[po_id], backref="lines")

    raw_material_id = db.Column(db.Integer, db.ForeignKey('raw_materials.id'), nullable=False)
    raw_material = db.relationship("RawMaterial", foreign_keys=[raw_material_id])

    ordered_qty = db.Column(db.Float, nullable=False)
    rate = db.Column(db.Float, nullable=False)
    unit_id = db.Column(db.Integer, db.ForeignKey("units.id"), nullable=False)
    unit = db.relationship("Unit", foreign_keys=[unit_id])

    tax_rate_id = db.Column(db.Integer, db.ForeignKey("tax_rates.id"), nullable=False)
    tax_rate = db.relationship("TaxRate", foreign_keys=[tax_rate_id])

    discount_percent = db.Column(db.Float, default=0, nullable=False)
    @property
    def received_qty(self):
        # Sirf Draft se aage badhi GRN Lines count hoti hain - Draft abhi "pakka" nahi he
        total = 0
        for line in self.grn_lines:
            if line.grn.status != "Draft":
                total += line.received_qty
        return total

    @property
    def remaining_qty(self):
        return self.ordered_qty - self.received_qty            

class PurchaseOrderCharge(CreatedAtMixin, db.Model):
    __tablename__ = "purchase_order_charges"

    id = db.Column(db.Integer, primary_key=True)
    po_id = db.Column(db.Integer, db.ForeignKey("purchase_orders.id"), nullable=False)
    po = db.relationship("PurchaseOrder", foreign_keys=[po_id], backref="charge_lines")

    charge_id = db.Column(db.Integer, db.ForeignKey('charges.id'), nullable=False)  
    charge = db.relationship("Charge", foreign_keys=[charge_id])

    amount = db.Column(db.Float, nullable=False)
    # "add" total mein judta hai. "minus" total se katta hai.
    effect = db.Column(db.String(10), nullable=False)  

class PurchaseOrderRevision(CreatedAtMixin, db.Model):
    # F10: PO confirm karte waqt vendor ke kehne par rate / qty / tax / charge badle to purana -> naya yahan likha rehta hai.
    __tablename__ = "purchase_order_revisions"

    id = db.Column(db.Integer, primary_key=True)
    po_id = db.Column(db.Integer, db.ForeignKey("purchase_orders.id"), nullable=False)
    po = db.relationship("PurchaseOrder", foreign_keys=[po_id], backref="revisions")
    note = db.Column(db.Text, nullable=False)

class GRN(CreatedAtMixin, db.Model):
    __tablename__="grns"

    id = db.Column(db.Integer, primary_key=True)
    grn_no = db.Column(db.String(20), unique=True, nullable=False)

    po_id = db.Column(db.Integer, db.ForeignKey("purchase_orders.id"), nullable=False)
    po = db.relationship("PurchaseOrder", foreign_keys=[po_id], backref="grns")

    grn_date = db.Column(db.Date, nullable=False)
    challan_no = db.Column(db.String(50), nullable=True)
    transporter = db.Column(db.String(100), nullable=True)
    vehicle_no = db.Column(db.String(20), nullable=True)
    gross_weight = db.Column(db.Float, nullable=True)

    # W1 "kisne kiya" (U2): login user se apne aap bharta hai; purane rows me NULL (list me "—")
    created_by_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=True)
    created_by = db.relationship("User", foreign_keys="GRN.created_by_id")
    posted_by_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=True)
    posted_by = db.relationship("User", foreign_keys="GRN.posted_by_id")
    status = db.Column(db.String(20), default="Pending QC", nullable=False)
    remarks = db.Column(db.String(255), nullable=True)

    is_deleted = db.Column(db.Boolean, default=False, nullable=False)

# GRN ke bill ka helper (neeche GRN class me jodna mushkil hai kyunki GRN pehle define hai, isliye alag function)
def _grn_billing_invoice(grn):
    # Is GRN ka chalta hua bill (Draft ya Posted). Cancelled / remove kiya hua nahi ginte. Nahi hai to None.
    # Purane bills GRN ke lots se jude the (grn_id nahi tha), isliye lines ke raaste dhoondte hain.
    for line in grn.lines:
        for invoice_line in line.invoice_lines:
            invoice = invoice_line.invoice
            if invoice.is_deleted or invoice.status == "Cancelled":
                continue
            return invoice
    return None


def _grn_billing_data(grn):
    # "Create bill" panel (JS) ke liye: is GRN ki saari lines, PO ka rate + tax, aur QC ka result
    po = grn.po
    branch = po.warehouse.branch if po and po.warehouse else None
    tax_type = "intra" if (po and branch and po.vendor and po.vendor.state_id == branch.state_id) else "inter"
    lines = []
    for grn_line in grn.lines:
        po_line = grn_line.po_line
        material = po_line.raw_material if po_line else None
        qc = grn_line.final_qc
        lines.append({
            "id": grn_line.id,
            "material": (material.code + " " + material.name) if material else "",
            "lot": grn_line.batch_lot_no,
            "unit": po_line.unit.code if po_line and po_line.unit else "",
            "received": grn_line.received_qty,
            "passed": qc.passed_qty if qc else 0,
            "rejected": qc.rejected_qty if qc else 0,
            "rate": po_line.rate if po_line else 0,
            "tax_id": po_line.tax_rate_id if po_line else None,
        })
    return {"grn_id": grn.id, "grn_no": grn.grn_no, "po_no": po.po_no if po else "",
            "vendor": po.vendor.name if po and po.vendor else "", "tax_type": tax_type, "lines": lines}


# GRN class upar bani hai; usme ye do property yahin se jodte hain (GRN.billing_invoice / GRN.billing_data)
GRN.billing_invoice = property(_grn_billing_invoice)
GRN.billing_data = property(_grn_billing_data)


class GRNLine(CreatedAtMixin, db.Model):
    __tablename__ = "grn_lines"

    id = db.Column(db.Integer, primary_key=True)
    grn_id = db.Column(db.Integer, db.ForeignKey("grns.id"), nullable=False)
    grn = db.relationship("GRN", foreign_keys=[grn_id], backref="lines")

    po_line_id = db.Column(db.Integer, db.ForeignKey("purchase_order_lines.id"), nullable=False)
    po_line = db.relationship("PurchaseOrderLine", foreign_keys=[po_line_id], backref='grn_lines')

    received_qty = db.Column(db.Float, nullable=False)
    batch_lot_no = db.Column(db.String(30), nullable=False)
    mfg_date = db.Column(db.Date, nullable=True)

    # Rack (client change #10): QC pass hone ke baad maal store warehouse ke is rack me rakha jayega. Optional — purani GRN me khaali.
    # Rack hamesha PO ke store (RM) warehouse ka hota hai (grns/routes.py me jaanch).
    rack_id = db.Column(db.Integer, db.ForeignKey("racks.id"), nullable=True)
    rack = db.relationship("Rack", foreign_keys=[rack_id])

    @property
    def final_qc(self):
        # Is lot ka final QC result (Draft nahi, remove nahi). Nahi hua to None.
        return InwardQC.query.filter(
            InwardQC.grn_line_id == self.id,
            InwardQC.is_deleted == False,
            InwardQC.status != "Draft",
        ).order_by(InwardQC.id.desc()).first()

    @property
    def passed_qty(self):
        # QC me jitna maal PASS hua (bill sirf isi par ban sakta hai). QC nahi hua to 0.
        qc = self.final_qc
        return qc.passed_qty if qc else 0

    @property
    def billed_qty(self):
        # Is lot par bane bill-lines ka jod. Cancelled / remove kiye hue bill ki quantity nahi ginte.
        total = 0
        for line in self.invoice_lines:
            if line.invoice.is_deleted or line.invoice.status == "Cancelled":
                continue
            total += line.qty
        return round(total, 4)

    @property
    def rejected_qty(self):
        qc = self.final_qc
        return qc.rejected_qty if qc else 0

    @property
    def billable_qty(self):
        # Client rule (2026-10-14): vendor ka bill final hota hai, to bill GRN me aayi POORI qty ka banta hai (rejected samet).
        # QC final hone ke baad hi, aur tab tak jab tak is GRN par koi chalta hua bill nahi hai.
        if self.final_qc is None or _grn_billing_invoice(self.grn) is not None:
            return 0
        return max(round(self.received_qty - self.billed_qty, 4), 0)        


class InwardQC(CreatedAtMixin, db.Model):
    # Ek QC = ek GRN line (material + batch/lot) ki inspection
    __tablename__ = "inward_qc"

    id = db.Column(db.Integer, primary_key=True)
    qc_no = db.Column(db.String(20), unique=True, nullable=False)

    # Poori GRN nahi — uski ek line
    grn_line_id = db.Column(db.Integer, db.ForeignKey("grn_lines.id"), nullable=False)
    grn_line = db.relationship("GRNLine", foreign_keys=[grn_line_id])

    inspection_date = db.Column(db.Date, nullable=False)
    # Auth/User master baad me — abhi naam text
    inspector = db.Column(db.String(100), nullable=False)
    # W2 "zimmedar" (U4): dropdown se chuna user; upar wala text column uska naam-snapshot hai (print / purane rows ke liye)
    inspector_user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=True)
    inspector_user = db.relationship("User", foreign_keys="InwardQC.inspector_user_id")

    sample_size = db.Column(db.Float, nullable=False)
    passed_qty = db.Column(db.Float, nullable=False)
    rejected_qty = db.Column(db.Float, nullable=False)

    # F11: QC report / certificate ki file (optional). DB me path hamesha "/" se: "inward_qc/<id>/<naam>" (UPLOAD_FOLDER ke andar)
    report_file = db.Column(db.String(255), nullable=True)

    # W1 "kisne kiya" (U2): login user se apne aap bharta hai; purane rows me NULL (list me "—")
    created_by_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=True)
    created_by = db.relationship("User", foreign_keys="InwardQC.created_by_id")

    # Draft / Passed / Partial / Failed
    status = db.Column(db.String(20), default="Draft", nullable=False)
    remarks = db.Column(db.String(255), nullable=True)

    is_deleted = db.Column(db.Boolean, default=False, nullable=False)

class Charge(CreatedAtMixin, db.Model):
    __tablename__ = 'charges'

    id = db.Column(db.Integer, primary_key=True)
    code = db.Column(db.String(20), unique=True, nullable=False)
    name = db.Column(db.String(100), nullable=False)
    is_active = db.Column(db.Boolean, default=True)
    is_deleted = db.Column(db.Boolean, default=False)

class State(CreatedAtMixin, db.Model):
    # State / UT master. GST state code yahin se aayega (CGST+SGST vs IGST decide karne ke liye)
    __tablename__ = "states"

    id = db.Column(db.Integer, primary_key=True)
    # Auto serial (Charges jaisa) - route generate karta hai, form se nahi aata
    code = db.Column(db.String(20), unique=True, nullable=False)
    name = db.Column(db.String(100), nullable=False)
    # Government code (Gujarat = 24). String(2) isliye ki 01/02 ka leading zero na ude.
    # DB level pe unique nahi - duplicate check route me hota hai (soft-delete + restore flow ke liye)
    gst_state_code = db.Column(db.String(2), nullable=False)
    is_active = db.Column(db.Boolean, default=True, nullable=False)
    is_deleted = db.Column(db.Boolean, default=False, nullable=False)


class VendorType(CreatedAtMixin, db.Model):
    # Vendor Type master — Vendor form ke "Vendor type" dropdown ki source.
    # Pehle ye dropdown hardcoded tha (5 options). Ab ye master table hai, aur
    # migration me wahi purane 5 options seed kiye gaye hain.
    # Vendor.vendor_type_id isse link hoga (OPTIONAL / nullable FK).
    __tablename__ = "vendor_types"

    id = db.Column(db.Integer, primary_key=True)
    # Auto serial (Charges / State jaisa) — route generate karta hai, form se nahi aata
    code = db.Column(db.String(20), unique=True, nullable=False)
    name = db.Column(db.String(100), nullable=False)
    is_active = db.Column(db.Boolean, default=True, nullable=False)
    is_deleted = db.Column(db.Boolean, default=False, nullable=False)


class ProductionOrder(CreatedAtMixin, db.Model):
    # Finished product banane ka order. Recipe yahan copy hoti hai, product master se live nahi judti.
    __tablename__ = "production_orders"

    id = db.Column(db.Integer, primary_key=True)
    prod_no = db.Column(db.String(20), unique=True, nullable=False)

    product_id = db.Column(db.Integer, db.ForeignKey("products.id"), nullable=False)
    product = db.relationship("Product", foreign_keys=[product_id])

    # Kis production line me chal raha hai: Queue se Start karte waqt chuni jaati hai (lines bani hon tab zaroori)
    line_id = db.Column(db.Integer, db.ForeignKey("production_lines.id"), nullable=True)
    line = db.relationship("ProductionLine", foreign_keys=[line_id])
    # Line ki daily capacity se kam kaam laga ho to kitna KG khaali raha aur kyun (client change #1: reason mandatory)
    under_capacity_kg = db.Column(db.Float, nullable=True)
    under_capacity_reason = db.Column(db.String(255), nullable=True)

    order_date = db.Column(db.Date, nullable=False)
    planned_qty = db.Column(db.Float, nullable=False)
    # KG product pe 1. Doosri unit pe ek piece ka weight, taaki batch KG nikal sake.
    unit_weight = db.Column(db.Float, default=1, nullable=False)
    status = db.Column(db.String(20), default="Draft", nullable=False)
    remarks = db.Column(db.String(255), nullable=True)
    is_deleted = db.Column(db.Boolean, default=False, nullable=False)

    # Plan (order banate waqt ka andaza; asli time baad me Routing tracker se milaya jayega)
    planned_start_date = db.Column(db.Date, nullable=True)
    planned_end_date = db.Column(db.Date, nullable=True)
    planned_hours = db.Column(db.Float, nullable=True)           # saare stages ke ghante ka jod
    planned_days = db.Column(db.Integer, nullable=True)          # kaam ke din (Sunday off)
    daily_capacity = db.Column(db.Float, nullable=True)          # roz ka maximum, KG (sabse dheeme stage se)
    bottleneck_stage = db.Column(db.String(100), nullable=True)  # kaunsa stage sabse dheema hai

    # Queue: open orders ek line me chalte hain (1 = sabse pehle). Status: Draft -> Released -> In production -> (Completed baad me) / Cancelled.
    queue_position = db.Column(db.Integer, nullable=True)
    needed_by_date = db.Column(db.Date, nullable=True)           # client ko kab tak chahiye (optional); der hone par list me "Late" dikhta hai
    earliest_start_date = db.Column(db.Date, nullable=True)      # isse pehle start nahi; asli start / end queue + machines + RM se nikalte hain
    # Production planning (client meeting 2, #6): order form me line / machine nahi chunte; pehle default machines se andaza plan banta hai (False),
    # production manager Planning page par line + machines chun kar pakka karta hai (True). Release tabhi jab True. Purane orders True.
    plan_confirmed = db.Column(db.Boolean, default=True, server_default="1", nullable=False)
    # Bundle (client meeting 2, #5): ek party ke order me kai products ho to har product ka apna normal PROD order banta hai
    # (recipe, stages, line sab alag), par sab ek hi bundle number (BND-2026-001) se jude rehte hain. Single order me khaali.
    bundle_no = db.Column(db.String(20), nullable=True, index=True)
    started_date = db.Column(db.Date, nullable=True)             # "Start production" dabane ka din

    # Cancel: order delete nahi hota, status "Cancelled" + wajah (audit trail ke liye)
    cancel_reason = db.Column(db.String(255), nullable=True)
    cancelled_at = db.Column(db.DateTime, nullable=True)

    # Extra pieces %: planned_qty (jo banana hai) = customer qty x (1 + extra_percent/100), upar round. Recipe / packing is planned_qty se nikalti hai,
    # isliye extra pieces ka metal apne aap judta hai. Scrap ka cushion alag hai (material-wise Spare %). 0 = extra nahi.
    # (Purane orders me ye C18 "metal for scrap" tha — wo purane orders jaise hain, migration unhe badalta nahi.)
    extra_percent = db.Column(db.Float, default=0, server_default="0", nullable=False)
    # Review: Sales Finalize se bana Draft order "Needs review" (False) hota hai — Production order form me kis ke liye / extra pieces / spare % / dates
    # dekh ke "Confirm order" dabane par True. False tak Plan aur Release band. Form se bane aur purane orders True.
    reviewed = db.Column(db.Boolean, default=True, server_default="1", nullable=False)
    # C18: order complete hone par good qty ordered se kam ho to user ka faisla: "Cover from stock" / "Balance order" / "Closed as is" (+ note).
    short_action = db.Column(db.String(20), nullable=True)
    short_note = db.Column(db.String(255), nullable=True)
    short_resolved_at = db.Column(db.DateTime, nullable=True)
    # Balance order: kami poori karne ke liye bana naya order, original order ki id yahan (card par "Balance of PROD-...").
    balance_for_id = db.Column(db.Integer, db.ForeignKey("production_orders.id"), nullable=True)
    balance_for = db.relationship("ProductionOrder", remote_side=[id], foreign_keys=[balance_for_id])
    # --- kaun ne kiya (W1, login user se apne aap; purane rows NULL) ---
    created_by_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=True)
    created_by = db.relationship("User", foreign_keys="ProductionOrder.created_by_id")
    released_by_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=True)
    released_by = db.relationship("User", foreign_keys="ProductionOrder.released_by_id")
    cancelled_by_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=True)
    cancelled_by = db.relationship("User", foreign_keys="ProductionOrder.cancelled_by_id")


    @property
    def issue_status(self):
        # Material issue ka haal, quantity se nikala (status column me store nahi): Not issued / Partly issued / Fully issued
        if not self.lines:
            return "No materials"
        issued_any = False
        all_done = True
        for line in self.lines:
            if line.issued_qty > 0:
                issued_any = True
            if line.remaining_qty > 0:
                all_done = False
        if all_done:
            return "Fully issued"
        return "Partly issued" if issued_any else "Not issued"


class ProductionOrderLine(CreatedAtMixin, db.Model):
    # Us din ki recipe copy: ratio aur required qty. Recipe line ki id yahan nahi.
    __tablename__ = "production_order_lines"

    id = db.Column(db.Integer, primary_key=True)
    production_order_id = db.Column(db.Integer, db.ForeignKey("production_orders.id"), nullable=False)
    production_order = db.relationship("ProductionOrder", foreign_keys=[production_order_id], backref="lines")

    raw_material_id = db.Column(db.Integer, db.ForeignKey("raw_materials.id"), nullable=False)
    raw_material = db.relationship("RawMaterial", foreign_keys=[raw_material_id])

    ratio_percent = db.Column(db.Float, nullable=False)
    required_qty = db.Column(db.Float, nullable=False)
    is_flux = db.Column(db.Boolean, default=False, nullable=False)
    # True = user ne packaging / extra RM add kiya. Ratio nahi, qty seedha type hoti hai.
    is_extra = db.Column(db.Boolean, default=False, nullable=False)
    # True = product ke Packing Material section se aayi line (spool / sleeve / box); qty order KG / kg_per_pack
    is_packing = db.Column(db.Boolean, default=False, nullable=False)
    # Recipe se copy: ye material kis stage me jaata hai (order par freeze; master badle to purana order na badle)
    work_stage_id = db.Column(db.Integer, db.ForeignKey("work_stage.id"), nullable=True)
    work_stage = db.relationship("WorkStage", foreign_keys=[work_stage_id])
    # Stage complete par likhi gayi asli RM use (ek hi baar, rounds nahi). None = abhi likhi nahi (purane orders me bhi None: output par
    # WIP ka saara maal use ginte hain, pehle jaisa).
    used_qty = db.Column(db.Float, nullable=True)
    # Extra material allowance (%): har RM ka apna % (order banate waqt). Itna extra issue ho sakta hai (kharab / bacha maal ke liye);
    # zaroori nahi: jo use na ho wo output se pehle store me wapas aata hai.
    allowance_percent = db.Column(db.Float, default=0, server_default="0", nullable=False)
    # Packing line ho to "har kg_per_pack KG par 1 pack" (product ki packing item se copy). Routing me KG se pack ginti isi se nikalti hai.
    kg_per_pack = db.Column(db.Float, nullable=True)

    @property
    def allowance_qty(self):
        return round((self.required_qty or 0) * (self.allowance_percent or 0) / 100, 4)

    @property
    def issued_qty(self):
        # Is line ke liye ab tak kitna RM production ko diya gaya: Draft + Posted issues ginte hain
        # (Cancelled / remove kiye hue nahi) — wahi tarika jo bill me "billed qty" ka hai
        total = 0
        for issue_line in self.issue_lines:
            issue = issue_line.issue
            if issue.is_deleted or issue.status == "Cancelled":
                continue
            total += issue_line.qty - issue_line.returned_qty        # Material return ka wapas aaya hissa ghata do
        return round(total, 4)

    @property
    def remaining_qty(self):
        # Zaroorat ka wo hissa jo abhi issue hona baaki hai (allowance alag). Stage ki RM use likh di gayi ho to aur kuch issue nahi hona.
        if self.used_qty is not None:
            return 0
        return max(round(self.required_qty - self.issued_qty, 4), 0)

    @property
    def allowance_remaining_qty(self):
        # Allowance ka wo hissa jo abhi issue ho sakta hai: (zaroorat + allowance) - ab tak issue, par zaroorat wale hisse ke baad ka
        if self.used_qty is not None:
            return 0
        total_left = round(self.required_qty + self.allowance_qty - self.issued_qty, 4)
        return max(round(total_left - self.remaining_qty, 4), 0)

    @property
    def open_demand_qty(self):
        # Material plan / alerts ke liye: abhi aur kitna maal chahiye hoga (zaroorat + allowance), stage ki use likh di ho to 0
        return round(self.remaining_qty + self.allowance_remaining_qty, 4)

    @property
    def leftover_qty(self):
        # Stage me use likhne ke baad jo issued maal production me bacha hai (output se pehle wapas karna hai); use likhi na ho to 0
        if self.used_qty is None:
            return 0
        return max(round(self.issued_qty - self.used_qty, 4), 0)


class PaymentTerm(CreatedAtMixin, db.Model):
    # Payment Terms master — Vendor / Customer / Purchase order forms ke
    # "Payment terms" dropdown ki source. Pehle ye dropdown 3 jagah hardcoded
    # tha (5 options). Ab ye master table hai, aur migration me wahi purane
    # 5 options seed kiye gaye hain.
    # Vendor.payment_terms_id / Customer.payment_terms_id /
    # PurchaseOrder.payment_terms_id isse link honge (sab OPTIONAL / nullable FK).
    __tablename__ = "payment_terms"

    id = db.Column(db.Integer, primary_key=True)
    # Auto serial (Charges / State / Vendor Type jaisa) — route generate karta hai, form se nahi aata
    code = db.Column(db.String(20), unique=True, nullable=False)
    name = db.Column(db.String(100), nullable=False)
    # Credit days (Net 30 = 30). Invoice ki due date = invoice date + days. Khaali = credit nahi diya (invoice date par hi due)
    days = db.Column(db.Integer, nullable=True)
    is_active = db.Column(db.Boolean, default=True, nullable=False)
    is_deleted = db.Column(db.Boolean, default=False, nullable=False)


class PartyDocument(CreatedAtMixin, db.Model):
    # Vendor/Customer dono ke uploaded documents (GST cert, PAN, etc.) yahan store hote hain —
    # party_type ("vendor"/"customer") + party_id batata hai kis record ka document hai.
    # Spec §10.4 — ek hi shared table, do alag tables nahi.
    __tablename__ = "party_documents"

    id = db.Column(db.Integer, primary_key=True)
    party_type = db.Column(db.String(20), nullable=False)
    party_id = db.Column(db.Integer, nullable=False)

    document_title = db.Column(db.String(100), nullable=True)
    file_name = db.Column(db.String(255), nullable=False)
    file_path = db.Column(db.String(255), nullable=False)
    file_size = db.Column(db.Integer, nullable=True)

    uploaded_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)
    is_deleted = db.Column(db.Boolean, default=False, nullable=False)

class RejectionMemo(CreatedAtMixin, db.Model):
    __tablename__ = "rejection_memos"

    id = db.Column(db.Integer, primary_key=True)
    memo_no = db.Column(db.String(20), unique=True, nullable=False)

    inward_qc_id = db.Column(db.Integer, db.ForeignKey("inward_qc.id"), unique=True, nullable=False)
    inward_qc = db.relationship("InwardQC", foreign_keys=[inward_qc_id], backref=db.backref("memo", uselist=False))

    memo_date = db.Column(db.Date, nullable=False)
    rejected_qty = db.Column(db.Float, nullable=False)   # snapshot
    reason = db.Column(db.String(255), nullable=True)
    status = db.Column(db.String(20), default="Issued", nullable=False)

    # W1 "kisne kiya" (U2): login user se apne aap bharta hai; purane rows me NULL (list me "—")
    created_by_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=True)
    created_by = db.relationship("User", foreign_keys="RejectionMemo.created_by_id")

    is_deleted = db.Column(db.Boolean, default=False, nullable=False)

class RMQCParameter(CreatedAtMixin, db.Model):
    __tablename__ = "rm_qc_parameters"

    id = db.Column(db.Integer, primary_key=True)

    raw_material_id = db.Column(db.Integer, db.ForeignKey("raw_materials.id"), nullable=False)
    raw_material = db.relationship("RawMaterial", foreign_keys=[raw_material_id], backref="qc_parameters")

    name = db.Column(db.String(100), nullable=False)
    unit_label = db.Column(db.String(20), nullable=True)
    
    # "range" = number type hota hai, min/max se pass-fail; "pass_fail" = lab seedha Pass/Fail chune (visual jaisa)
    check_type = db.Column(db.String(20), default="range", nullable=False)
    # Dono optional: purity me sirf min, impurity me sirf max, gauge me dono
    min_value = db.Column(db.Float, nullable=True)
    max_value = db.Column(db.Float, nullable=True)

    # Chhota number pehle dikhega
    sort_order = db.Column(db.Integer, default=0, nullable=False)

    is_active = db.Column(db.Boolean, default=True, nullable=False)
    is_deleted = db.Column(db.Boolean, default=False, nullable=False)



class InwardQCResult(CreatedAtMixin, db.Model):
    # Ek inspection (InwardQC) ke ek parameter ka result: "Purity 99.7 -> Pass".
    # Parameter ka naam / unit / limits yahan COPY (snapshot) hote hain. Baad me template badle
    # ya parameter remove ho jaye to bhi purana result waisa hi rahe (production order me recipe copy jaisa).
    __tablename__ = "inward_qc_results"

    id = db.Column(db.Integer, primary_key=True)

    inward_qc_id = db.Column(db.Integer, db.ForeignKey("inward_qc.id"), nullable=False)
    # backref: inspection.results = us inspection ke saare parameter results
    inward_qc = db.relationship("InwardQC", foreign_keys=[inward_qc_id], backref="results")

    # Sirf reference ke liye. Asli data neeche ki copy me hai (parameter badle/hate to bhi result safe)
    parameter_id = db.Column(db.Integer, db.ForeignKey("rm_qc_parameters.id"), nullable=True)

    # ---- Snapshot: result save karte waqt parameter ki copy ----
    parameter_name = db.Column(db.String(100), nullable=False)
    unit_label = db.Column(db.String(20), nullable=True)
    check_type = db.Column(db.String(20), nullable=False)
    min_value = db.Column(db.Float, nullable=True)
    max_value = db.Column(db.Float, nullable=True)

    # ---- Lab ka result ----
    # Range parameter me naapi hui value; pass/fail parameter me koi number nahi hota (isliye nullable)
    actual_value = db.Column(db.Float, nullable=True)
    # True = pass, False = fail. Server nikalta hai (range: limits se; pass/fail: lab ka chuna hua jawab)
    passed = db.Column(db.Boolean, nullable=False)

    @property
    def standard_text(self):
        # Parameter ki limit padhne layak text me: "Min 90" / "2 to 3.05" / "Max 0.1" / "Pass / Fail"
        if self.check_type == "pass_fail":
            return "Pass / Fail"
        if self.min_value is not None and self.max_value is not None:
            return f"{self.min_value:g} to {self.max_value:g}"
        if self.min_value is not None:
            return f"Min {self.min_value:g}"
        if self.max_value is not None:
            return f"Max {self.max_value:g}"
        return "—"

    @property
    def fail_text(self):
        # Memo ke reason ke liye: fail hue parameter ka ek line ka text
        if self.check_type == "pass_fail":
            return f"{self.parameter_name} failed"
        unit = f" {self.unit_label}" if self.unit_label else ""
        return f"{self.parameter_name} {self.actual_value:g}{unit} (standard: {self.standard_text}{unit})"

    @property
    def summary(self):
        # View panel (JS) ke liye ek dictionary: template me data-attribute me JSON ban kar jayegi
        return {
            "name": self.parameter_name,
            "unit": self.unit_label or "",
            "standard": self.standard_text,
            "actual": None if self.actual_value is None else f"{self.actual_value:g}",
            "passed": self.passed,
        }

class PurchaseInvoice(CreatedAtMixin, db.Model):
    __tablename__ = "purchase_invoices"

    id = db.Column(db.Integer, primary_key=True)
    # Hamara apna number (PI-2026-001): route banata hai. Vendor ke bill ka number alag column me hai.
    pi_no = db.Column(db.String(20), unique=True, nullable=False)

    vendor_id = db.Column(db.Integer, db.ForeignKey("vendors.id"), nullable=False)
    vendor = db.relationship("Vendor", foreign_keys=[vendor_id])

    # Vendor ke bill par jo number likha hai. Ek vendor ka same number do baar nahi (route check karega)
    vendor_invoice_no = db.Column(db.String(50), nullable=False)
    invoice_date = db.Column(db.Date, nullable=False)

    # "intra" = CGST + SGST (vendor ka state = hamare branch ka state), "inter" = IGST. Bill banate waqt ki copy
    tax_type = db.Column(db.String(10), nullable=False)

    # Draft -> Posted -> Cancelled. Draft aur Posted dono "billed" ginte hain (lot do baar bill na ho);
    # Cancelled bill ki quantity wapas khul jaati hai
    status = db.Column(db.String(20), default="Draft", nullable=False)
    remarks = db.Column(db.String(255), nullable=True)

    # Totals save / post par server nikaal ke yahan rakhta hai (rupee, 2 decimal tak round)
    subtotal = db.Column(db.Float, default=0, nullable=False)       # discount ke baad, tax se pehle
    tax_total = db.Column(db.Float, default=0, nullable=False)
    charges_total = db.Column(db.Float, default=0, nullable=False)  # freight / other charges: Add (+) aur Minus (-) ka jod
    total_amount = db.Column(db.Float, default=0, nullable=False)   # vendor ko dena baaki

    # W1 "kisne kiya" (U2): login user se apne aap bharta hai; purane rows me NULL (list me "—")
    created_by_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=True)
    created_by = db.relationship("User", foreign_keys="PurchaseInvoice.created_by_id")
    posted_by_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=True)
    posted_by = db.relationship("User", foreign_keys="PurchaseInvoice.posted_by_id")
    cancelled_by_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=True)
    cancelled_by = db.relationship("User", foreign_keys="PurchaseInvoice.cancelled_by_id")

    # Client rule: ek GRN = ek bill. Purane bills (lot-wise bane the) me ye khaali hai.
    grn_id = db.Column(db.Integer, db.ForeignKey("grns.id"), nullable=True)
    grn = db.relationship("GRN", foreign_keys=[grn_id], backref="bills")

    # F9: naye bill me GST items + charges ke total par (True). Purane bills me False (server_default): unka total nahi badla.
    gst_on_charges = db.Column(db.Boolean, default=True, server_default=db.false(), nullable=False)

    is_deleted = db.Column(db.Boolean, default=False, nullable=False)

    # Accounts A5: bill ka hisaab — kitna diya (Posted payments ki allocation), kitna debit note (Posted purchase return), kitna dena baaki
    @property
    def paid(self):
        old = sum(a.amount for a in self.payment_allocations if a.payment and a.payment.status == "Posted")
        return round(old + posted_ref_total(self.bill_refs), 2)        # + Tally Payment voucher ke bill-wise refs

    @property
    def credited(self):
        return round(sum(r.total_amount for r in self.returns if r.status == "Posted"), 2)

    @property
    def outstanding(self):
        if self.status != "Posted" or self.is_deleted:
            return 0.0
        return round(max(self.total_amount - self.paid - self.credited, 0), 2)

    @property
    def due_on(self):
        # Vendor ke payment terms ke days se; terms na ho to Tally ledger ka "Default credit period"; wo bhi na ho to bill ki date par hi due
        terms = self.vendor.payment_terms if self.vendor else None
        days = terms.days if terms is not None and terms.days is not None else None
        if days is None and self.vendor is not None and self.vendor.ledger is not None:
            days = self.vendor.ledger.credit_days
        return self.invoice_date + timedelta(days=days or 0)

    def days_overdue(self, as_on):
        return (as_on - self.due_on).days

    @property
    def po(self):
        # Bill kis PO ka hai (list me PO-wise grouping ke liye). Naye bill me GRN se; purane (lot-wise) bill me pehli line ke GRN se.
        if self.grn is not None:
            return self.grn.po
        for line in self.lines:
            grn_line = line.grn_line
            if grn_line is not None and grn_line.grn is not None:
                return grn_line.grn.po
        return None

    @property
    def lines_tax_total(self):
        # Sirf lines ka GST (charges ka GST nahi)
        total = 0
        for line in self.lines:
            total += line.tax_amount
        return round(total, 2)

    @property
    def charges_tax(self):
        # Charges par laga GST = bill ka poora GST - lines ka GST. Purane bills me 0.
        if not self.gst_on_charges:
            return 0
        return round(self.tax_total - self.lines_tax_total, 2)

    @property
    def rejected_note(self):
        # View panel ke liye: is bill me kitna maal QC me reject hua tha (bill me shamil hai, Return se handle hoga)
        rows = []
        for line in self.lines:
            grn_line = line.grn_line
            rejected = grn_line.rejected_qty if grn_line else 0
            if rejected > 0:
                rows.append({"material": line.raw_material.name if line.raw_material else "",
                             "qty": rejected, "unit": line.unit.code if line.unit else ""})
        return rows

    @property
    def active_returns(self):
        # Is bill ke wo returns jo abhi chal rahe hain (Cancelled / remove kiye hue nahi). backref: PurchaseReturn.invoice
        active = []
        for purchase_return in self.returns:
            if purchase_return.is_deleted or purchase_return.status == "Cancelled":
                continue
            active.append(purchase_return)
        return active

    @property
    def returned_amount(self):
        # Active returns ka total credit (vendor ne itna payable maaf kiya)
        total = 0
        for purchase_return in self.active_returns:
            total += purchase_return.total_amount
        return round(total, 2)

    @property
    def can_return(self):
        # Return sirf Posted bill par, aur tab jab kisi line ki kuch qty wapas bhejne ke liye bachi ho
        if self.status != "Posted":
            return False
        for line in self.lines:
            if line.returnable_qty > 0:
                return True
        return False

    @property
    def returns_summary(self):
        # View panel (JS) ke liye: is bill ke saare returns (Cancelled bhi, status ke saath), naye pehle
        rows = []
        for purchase_return in sorted(self.returns, key=lambda r: r.id, reverse=True):
            if purchase_return.is_deleted:
                continue
            rows.append({
                "pr_no": purchase_return.pr_no,
                "date": purchase_return.return_date.strftime("%d %b %Y") if purchase_return.return_date else "",
                "total": purchase_return.total_amount,
                "status": purchase_return.status,
            })
        return rows

class PurchaseInvoiceLine(CreatedAtMixin, db.Model):

    # Bill ki ek line = ek lot (GRN line) ka kitna hissa bill hua. Rate / tax yahan COPY (snapshot) rehte hain,
    # taaki baad me PO ya tax master badle to post ho chuka bill na badle.
    __tablename__ = "purchase_invoice_lines"

    id = db.Column(db.Integer, primary_key=True)

    invoice_id = db.Column(db.Integer, db.ForeignKey("purchase_invoices.id"), nullable=False)
    invoice = db.relationship("PurchaseInvoice", foreign_keys=[invoice_id], backref="lines")

    # Kaun sa lot. backref: grn_line.invoice_lines = is lot par bane saare bill-lines (billed qty isi se nikalegi)
    grn_line_id = db.Column(db.Integer, db.ForeignKey("grn_lines.id"), nullable=False)
    grn_line = db.relationship("GRNLine", foreign_keys=[grn_line_id], backref="invoice_lines")

    raw_material_id = db.Column(db.Integer, db.ForeignKey('raw_materials.id'), nullable=False)
    raw_material = db.relationship("RawMaterial", foreign_keys=[raw_material_id])

    unit_id = db.Column(db.Integer, db.ForeignKey("units.id"), nullable=False)
    unit = db.relationship("Unit", foreign_keys=[unit_id])

    qty = db.Column(db.Float, nullable=False)
    rate = db.Column(db.Float, nullable=False)
    discount_percent = db.Column(db.Float, default=0, nullable=False)

    tax_rate_id = db.Column(db.Integer, db.ForeignKey("tax_rates.id"), nullable=False)
    tax_rate = db.relationship("TaxRate", foreign_keys=[tax_rate_id])
    tax_percent = db.Column(db.Float, nullable=False)

    @property
    def taxable_amount(self):
        # Discount ke baad, tax se pehle: qty x rate, phir discount % kaat ke. Paise tak (2 decimal) round.
        return round(self.qty * self.rate * (1 - self.discount_percent / 100), 2)

    @property
    def tax_amount(self):
        # Is line ka GST: taxable amount ka tax_percent %
        return round(self.taxable_amount * self.tax_percent / 100, 2)

    @property
    def summary(self):
        # View panel (JS) ke liye ek dictionary: template me data-attribute me JSON ban kar jayegi
        gl = self.grn_line
        rm = self.raw_material
        return {
            "material": f"{rm.code} {rm.name}" if rm else "",
            "lot": gl.batch_lot_no if gl else "",
            "grn": gl.grn.grn_no if gl and gl.grn else "",
            "qty": f"{self.qty:g}",
            "unit": self.unit.code if self.unit else "",
            "rate": self.rate,
            "discount": self.discount_percent,
            "tax_percent": self.tax_percent,
            "taxable": self.taxable_amount,
            "tax": self.tax_amount,
        }

    @property
    def returned_qty(self):
        total = 0
        for return_line in self.return_lines:
            if return_line.purchase_return.is_deleted or return_line.purchase_return.status == "Cancelled":
                continue
            total += return_line.qty
        return round(total, 4)

    def returned_from(self, source):
        # Is bill line se "passed" ya "rejected" me se kitna wapas ja chuka (Cancelled / remove kiya hua return nahi ginte)
        total = 0
        for return_line in self.return_lines:
            if return_line.purchase_return.is_deleted or return_line.purchase_return.status == "Cancelled":
                continue
            if (return_line.source or "passed") == source:
                total += return_line.qty
        return round(total, 4)

    @property
    def rejected_cap(self):
        # Naye bill (GRN-wise) me QC me reject hua maal bhi bill me hai, to wo "Rejected" me se wapas ja sakta hai.
        # Purane bill me rejected maal bill hua hi nahi tha, isliye 0.
        if self.invoice is None or self.invoice.grn_id is None or self.grn_line is None:
            return 0
        return min(self.grn_line.rejected_qty or 0, self.qty)

    @property
    def passed_cap(self):
        return round(self.qty - self.rejected_cap, 4)

    @property
    def returnable_passed(self):
        return max(round(self.passed_cap - self.returned_from("passed"), 4), 0)

    @property
    def returnable_rejected(self):
        return max(round(self.rejected_cap - self.returned_from("rejected"), 4), 0)

    @property
    def returnable_qty(self):
        return round(self.returnable_passed + self.returnable_rejected, 4)

    @property
    def return_info(self):
        # Return panel (JS) ke liye: bill ki qty, kitna wapas ja chuka, kitna aur ja sakta hai,
        # aur paisa nikalne ke liye rate / discount / tax (panel me live value isi se dikhti hai)
        grn_line = self.grn_line
        material = self.raw_material
        return {
            "id": self.id,
            "material": f"{material.code} {material.name}" if material else "",
            "grn": grn_line.grn.grn_no if grn_line and grn_line.grn else "",
            "lot": grn_line.batch_lot_no if grn_line else "",
            "unit": self.unit.code if self.unit else "",
            "qty": self.qty,
            "returned": self.returned_qty,
            "returnable": self.returnable_qty,
            "returnable_passed": self.returnable_passed,
            "returnable_rejected": self.returnable_rejected,
            "rate": self.rate,
            "discount": self.discount_percent,
            "tax_percent": self.tax_percent,
        }

class PurchaseInvoiceCharge(CreatedAtMixin, db.Model):
    # Bill par extra charge (freight, packing, etc.): Charges Master se, PO ke charges jaisa.
    # "add" total badhata hai, "minus" total se ghatata hai.
    __tablename__ = "purchase_invoice_charges"

    id = db.Column(db.Integer, primary_key=True)

    invoice_id = db.Column(db.Integer, db.ForeignKey("purchase_invoices.id"), nullable=False)
    invoice = db.relationship("PurchaseInvoice", foreign_keys=[invoice_id], backref="charge_lines")

    charge_id = db.Column(db.Integer, db.ForeignKey("charges.id"), nullable=False)
    charge = db.relationship("Charge", foreign_keys=[charge_id])

    amount = db.Column(db.Float, nullable=False)
    effect = db.Column(db.String(10), nullable=False)   # "add" ya "minus"

    @property
    def signed_amount(self):
        # Total me asar: "add" ka +amount, "minus" ka -amount
        return -self.amount if self.effect == "minus" else self.amount

    @property
    def summary(self):
        # View panel (JS) ke liye dictionary
        return {"name": self.charge.name if self.charge else "Charge", "amount": self.amount, "effect": self.effect}

class PurchaseReturn(CreatedAtMixin, db.Model):
    # Posted bill ke against maal vendor ko wapas bhejna (debit note): vendor ka payable ghatata hai.
    # Bill jaisa hi header + lines pattern. Bill khud Posted hi rehta hai.
    __tablename__ = "purchase_returns"

    id = db.Column(db.Integer, primary_key=True)
    # Hamara number (PR-2026-001): route banata hai
    pr_no = db.Column(db.String(20), unique=True, nullable=False)

    # Kis bill ke against. backref: invoice.returns = is bill par bane saare returns
    invoice_id = db.Column(db.Integer, db.ForeignKey("purchase_invoices.id"), nullable=False)
    invoice = db.relationship("PurchaseInvoice", foreign_keys=[invoice_id], backref="returns")

    return_date = db.Column(db.Date, nullable=False)
    reason = db.Column(db.String(255), nullable=False)       # PRD: reason zaroori

    # W1 "kisne kiya" (U2): login user se apne aap bharta hai; purane rows me NULL (list me "—")
    created_by_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=True)
    created_by = db.relationship("User", foreign_keys="PurchaseReturn.created_by_id")
    cancelled_by_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=True)
    cancelled_by = db.relationship("User", foreign_keys="PurchaseReturn.cancelled_by_id")

    # Posted -> Cancelled (Draft nahi: return seedha post hota hai)
    status = db.Column(db.String(20), default="Posted", nullable=False)

    # Totals route nikaal ke rakhta hai (rupee, 2 decimal tak round)
    subtotal = db.Column(db.Float, default=0, nullable=False)     # discount ke baad, tax se pehle
    tax_total = db.Column(db.Float, default=0, nullable=False)
    charges_total = db.Column(db.Float, default=0, nullable=False)    # return charges: Add (+) aur Minus (-) ka jod
    total_amount = db.Column(db.Float, default=0, nullable=False)     # = subtotal + tax + charges; vendor ke payable se itna ghatega

    # F9: naye return me GST goods + charges ke total par (True). Purane returns me False (server_default): unka total nahi badla.
    gst_on_charges = db.Column(db.Boolean, default=True, server_default=db.false(), nullable=False)

    @property
    def lines_tax_total(self):
        total = 0
        for line in self.lines:
            total += line.tax_amount
        return round(total, 2)

    @property
    def charges_tax(self):
        # Charges par laga GST = return ka poora GST - goods lines ka GST. Purane returns me 0.
        if not self.gst_on_charges:
            return 0
        return round(self.tax_total - self.lines_tax_total, 2)

    is_deleted = db.Column(db.Boolean, default=False, nullable=False)


class PurchaseReturnLine(CreatedAtMixin, db.Model):
    # Return ki ek line = bill ki ek line ka kitna hissa wapas gaya. Rate / tax yahan nahi:
    # bill ki line se hi nikalenge (wo kabhi badalti nahi)
    __tablename__ = "purchase_return_lines"

    id = db.Column(db.Integer, primary_key=True)

    return_id = db.Column(db.Integer, db.ForeignKey("purchase_returns.id"), nullable=False)
    # "return" Python ka keyword hai, isliye relationship ka naam purchase_return
    purchase_return = db.relationship("PurchaseReturn", foreign_keys=[return_id], backref="lines")

    # backref: invoice_line.return_lines = is bill line par bane saare return-lines (returned qty isi se nikalegi)
    invoice_line_id = db.Column(db.Integer, db.ForeignKey("purchase_invoice_lines.id"), nullable=False)
    invoice_line = db.relationship("PurchaseInvoiceLine", foreign_keys=[invoice_line_id], backref="return_lines")

    # F7: ye maal "passed" me se wapas gaya ya "rejected" me se (client: return banate waqt puchna). Purani rows = passed.
    source = db.Column(db.String(10), default="passed", server_default="passed", nullable=False)

    qty = db.Column(db.Float, nullable=False)   
    
    @property
    def taxable_amount(self):
        line = self.invoice_line
        return round(self.qty * line.rate *(1 - line.discount_percent/100), 2)

    @property
    def tax_amount(self):
        return round(self.taxable_amount * self.invoice_line.tax_percent/100, 2)

    @property
    def summary(self):
        # View panel (JS) ke liye ek dictionary: material, lot, qty, aur bill line wala rate / discount / tax
        line = self.invoice_line
        grn_line = line.grn_line
        material = line.raw_material
        return {
            "material": f"{material.code} {material.name}" if material else "",
            "grn": grn_line.grn.grn_no if grn_line and grn_line.grn else "",
            "lot": grn_line.batch_lot_no if grn_line else "",
            "source": self.source or "passed",
            "qty": f"{self.qty:g}",
            "unit": line.unit.code if line.unit else "",
            "rate": line.rate,
            "discount": line.discount_percent,
            "tax_percent": line.tax_percent,
            "taxable": self.taxable_amount,
            "tax": self.tax_amount,
        }

class PurchaseReturnCharge(CreatedAtMixin, db.Model):
    # Return par extra charge (freight, handling, restocking fee...): Charges Master se, bill / PO ke charges jaisa.
    # Return ke total par asar: "add" total badhata hai (vendor hamara kharcha lauta raha hai),
    # "minus" total ghatata hai (vendor apni fees kaat raha hai).
    __tablename__ = "purchase_return_charges"

    id = db.Column(db.Integer, primary_key=True)

    return_id = db.Column(db.Integer, db.ForeignKey("purchase_returns.id"), nullable=False)
    purchase_return = db.relationship("PurchaseReturn", foreign_keys=[return_id], backref="charge_lines")

    charge_id = db.Column(db.Integer, db.ForeignKey("charges.id"), nullable=False)
    charge = db.relationship("Charge", foreign_keys=[charge_id])

    amount = db.Column(db.Float, nullable=False)
    effect = db.Column(db.String(10), nullable=False)   # "add" ya "minus"

    @property
    def signed_amount(self):
        # Return ke total par asar: "add" ka +amount, "minus" ka -amount
        return -self.amount if self.effect == "minus" else self.amount

    @property
    def summary(self):
        # View panel (JS) ke liye dictionary
        return {"name": self.charge.name if self.charge else "Charge", "amount": self.amount, "effect": self.effect}


# ======================= Inventory (stock ledger) =======================
# Stock ledger = bank ki passbook: ek baar likhi row kabhi badalti / mitti nahi. Galti = ulti row. Balance kahin store nahi
# hota — rows ka SUM hai. Saare rules app/inventory/posting.py me.

class StockLot(CreatedAtMixin, db.Model):
    # Ek lot = ek GRN line. lot_code hamara apna (LOT-0001); vendor ka batch number sirf copy hai.
    __tablename__ = "stock_lots"

    id = db.Column(db.Integer, primary_key=True)
    lot_code = db.Column(db.String(20), unique=True, nullable=False)

    # GRN wale lot ki GRN line. Opening stock (software shuru hone se pehle ka maal) ka koi GRN nahi hota, isliye khaali.
    grn_line_id = db.Column(db.Integer, db.ForeignKey("grn_lines.id"), unique=True, nullable=True)
    grn_line = db.relationship("GRNLine", foreign_keys=[grn_line_id], backref=db.backref("stock_lot", uselist=False))

    # "GRN" ya "OPENING". Opening lot me unit yahin likhi hoti hai (GRN lot me PO line ki unit se aati hai)
    source = db.Column(db.String(10), default="GRN", server_default="GRN", nullable=False)
    unit_id = db.Column(db.Integer, db.ForeignKey("units.id"), nullable=True)
    unit = db.relationship("Unit", foreign_keys=[unit_id])

    raw_material_id = db.Column(db.Integer, db.ForeignKey("raw_materials.id"), nullable=False)
    raw_material = db.relationship("RawMaterial", foreign_keys=[raw_material_id])

    vendor_batch_no = db.Column(db.String(30), nullable=True)

    @property
    def rack(self):
        # Rack GRN line par chuna jaata hai (opening stock lot ka koi rack nahi => None)
        return self.grn_line.rack if self.grn_line else None

    @property
    def unit_code(self):
        # Is lot ki unit ka code: opening lot me apni, GRN lot me PO line se
        if self.unit is not None:
            return self.unit.code
        po_line = self.grn_line.po_line if self.grn_line else None
        return po_line.unit.code if po_line and po_line.unit else ""


class StockMovement(CreatedAtMixin, db.Model):
    # Stock ki ek entry: qty aur value dono signed (+ aaya, - gaya). Kabhi UPDATE / DELETE nahi (neeche listener rokta hai).
    __tablename__ = "stock_movements"

    id = db.Column(db.Integer, primary_key=True)
    movement_date = db.Column(db.Date, nullable=False)          # document ki business date (GRN date, QC date, return date)

    raw_material_id = db.Column(db.Integer, db.ForeignKey("raw_materials.id"), nullable=False)
    raw_material = db.relationship("RawMaterial", foreign_keys=[raw_material_id])
    warehouse_id = db.Column(db.Integer, db.ForeignKey("warehouses.id"), nullable=False)
    warehouse = db.relationship("Warehouse", foreign_keys=[warehouse_id])
    lot_id = db.Column(db.Integer, db.ForeignKey("stock_lots.id"), nullable=False)
    lot = db.relationship("StockLot", foreign_keys=[lot_id], backref="movements")

    # GRN_RECEIPT, QC_OUT, QC_IN, PURCHASE_RETURN (reversal me wahi type, ulta sign)
    movement_type = db.Column(db.String(30), nullable=False)
    qty = db.Column(db.Float, nullable=False)                   # signed, 4 decimal
    value = db.Column(db.Float, nullable=False)                 # signed, 2 decimal (abhi PO rate par "estimated")

    ref_type = db.Column(db.String(20), nullable=False)         # GRN / QC / RETURN
    ref_id = db.Column(db.Integer, nullable=False)
    ref_no = db.Column(db.String(30), nullable=True)
    line_key = db.Column(db.String(30), nullable=False)         # document ki kaun si line (GRN line id / return line id)

    reverses_movement_id = db.Column(db.Integer, db.ForeignKey("stock_movements.id"), nullable=True, unique=True)
    note = db.Column(db.String(255), nullable=True)

    __table_args__ = (
        # Ek document line ka ek movement type do baar nahi (double click / dobara chalane se double entry nahi). Reversal rows chhoot.
        db.Index("uq_stock_movement_once", "ref_type", "ref_id", "line_key", "movement_type", unique=True,
                 sqlite_where=text("reverses_movement_id IS NULL")),
    )


@event.listens_for(StockMovement, "before_update")
def _stock_movement_no_update(mapper, connection, target):
    raise RuntimeError("Stock ledger rows are never edited. Add a reversing row instead.")


@event.listens_for(StockMovement, "before_delete")
def _stock_movement_no_delete(mapper, connection, target):
    raise RuntimeError("Stock ledger rows are never deleted. Add a reversing row instead.")



# ======================= Accounts A1: Voucher + entries (double-entry journal) =======================
# Ek Voucher = ek accounting event; uski VoucherEntry rows = Dr / Cr lines. Har voucher me Sum(Dr) = Sum(Cr) (posting.py check karta hai).
# Entries kabhi edit / delete nahi hoti — galti ho to ulta (reversal) voucher. Flow doc: accounts_flow_2026_11_25.md
class Voucher(CreatedAtMixin, db.Model):
    __tablename__ = "vouchers"

    id = db.Column(db.Integer, primary_key=True)
    voucher_no = db.Column(db.String(24), unique=True, nullable=False)          # PV/26-27/0014 (purane rows: SV-2026-0001)
    voucher_type = db.Column(db.String(20), nullable=False)                    # Sales / Receipt / Payment / Purchase / Journal / Contra / Credit note / Debit note / Opening
    # Tally jaisa numbering: har voucher type ka apna number (seq) har financial year (fy, jaise "2026-27") me 1 se shuru. (type, fy, seq) unique.
    fy = db.Column(db.String(7), nullable=True, index=True)
    seq = db.Column(db.Integer, nullable=True)
    voucher_date = db.Column(db.Date, nullable=False)
    narration = db.Column(db.String(255), nullable=True)
    # Kis document se bana (auto-posting): source_type = "sales_invoice" / "receipt" ..., source_id = uski id. Manual voucher me khali.
    source_type = db.Column(db.String(30), nullable=True)
    source_id = db.Column(db.Integer, nullable=True)
    status = db.Column(db.String(12), default="Posted", server_default="Posted", nullable=False)   # Posted / Reversed
    reverses_voucher_id = db.Column(db.Integer, db.ForeignKey("vouchers.id"), nullable=True)       # ye voucher kisko ulta karta hai
    reversal_reason = db.Column(db.String(255), nullable=True)
    created_by_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=True)
    created_by = db.relationship("User", foreign_keys=[created_by_id])
    # 8.3: accountant ne entry check karke "verify" kiya. Sirf nishaan hai: figures / Alter par asar nahi, par Alter hote hi nishaan hat jaata hai.
    verified_at = db.Column(db.DateTime, nullable=True)
    verified_by_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=True)
    verified_by = db.relationship("User", foreign_keys=[verified_by_id])
    entries = db.relationship("VoucherEntry", back_populates="voucher", order_by="VoucherEntry.id")

    @property
    def total_amount(self):
        return round(sum(e.amount for e in self.entries if e.side == "Dr"), 2)


class VoucherEntry(db.Model):
    __tablename__ = "voucher_entries"

    id = db.Column(db.Integer, primary_key=True)
    voucher_id = db.Column(db.Integer, db.ForeignKey("vouchers.id"), nullable=False, index=True)
    voucher = db.relationship("Voucher", back_populates="entries")
    ledger_id = db.Column(db.Integer, db.ForeignKey("ledgers.id"), nullable=False, index=True)
    ledger = db.relationship("Ledger", foreign_keys=[ledger_id])
    side = db.Column(db.String(2), nullable=False)                             # "Dr" ya "Cr"
    amount = db.Column(db.Numeric(14, 2, asdecimal=False), nullable=False)    # hamesha plus, 2 decimal (T1e: Numeric)
    narration = db.Column(db.String(255), nullable=True)


# Voucher Alter (Tally jaisa): entries sirf tab badal sakti hain jab posting.alter_voucher() ne session ka flag lagaya ho.
# Purani entries edit log me JSON snapshot ke roop me bachti hain (VoucherEditLog) — isliye audit trail rehta hai, kuch gaayab nahi hota.
ALTER_FLAG = "voucher_alter_allowed"


def entry_cents():
    # Voucher entry ki amount INTEGER paise me (SQL expression). Totals hamesha paise ke integer se jodte hain, taaki float ka bahut chhota farak kabhi na aaye.
    return db.cast(db.func.round(VoucherEntry.amount * 100), db.BigInteger)


@event.listens_for(VoucherEntry, "before_update")
def _voucher_entry_no_update(mapper, connection, target):
    if not object_session(target).info.get(ALTER_FLAG):
        raise RuntimeError("Voucher entries are never edited. Reverse the voucher instead.")


@event.listens_for(VoucherEntry, "before_delete")
def _voucher_entry_no_delete(mapper, connection, target):
    if not object_session(target).info.get(ALTER_FLAG):
        raise RuntimeError("Voucher entries are never deleted. Reverse the voucher instead.")


# Voucher ka edit log (Tally ke "Edit Log" jaisa): Created / Altered / Reversed — kaun, kab, kya pehle tha.
class VoucherEditLog(db.Model):
    __tablename__ = "voucher_edit_log"

    id = db.Column(db.Integer, primary_key=True)
    voucher_id = db.Column(db.Integer, db.ForeignKey("vouchers.id"), nullable=False, index=True)
    voucher = db.relationship("Voucher", backref=db.backref("edit_log", order_by="VoucherEditLog.id"))
    action = db.Column(db.String(12), nullable=False)                          # Created / Altered / Reversed / Verified / Unverified
    at = db.Column(db.DateTime, default=utc_now, nullable=False)
    by_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=True)
    by = db.relationship("User", foreign_keys=[by_id])
    note = db.Column(db.String(255), nullable=True)                            # kya badla (chhota text)
    before_json = db.Column(db.Text, nullable=True)                            # Altered: badlne se pehle ki date / narration / entries


# Bill-wise details (Tally ka "Agst Ref"): Receipt / Payment voucher ka paisa kaunse invoice / bill ke saamne laga.
# Voucher ka party ledger entry me jo amount hai, usme se refs ka jod kam = "On account" (advance) — wo alag se nahi rakhte, nikaalte hain.
# Voucher Reversed ho jaye to uske refs gine nahi jaate (invoice phir baaki). Alter par refs naye sire se likhte hain.
class VoucherBillRef(db.Model):
    __tablename__ = "voucher_bill_refs"

    id = db.Column(db.Integer, primary_key=True)
    voucher_id = db.Column(db.Integer, db.ForeignKey("vouchers.id"), nullable=False, index=True)
    voucher = db.relationship("Voucher", backref=db.backref("bill_refs", order_by="VoucherBillRef.id"))
    ledger_id = db.Column(db.Integer, db.ForeignKey("ledgers.id"), nullable=False)
    ledger = db.relationship("Ledger", foreign_keys=[ledger_id])
    sales_invoice_id = db.Column(db.Integer, db.ForeignKey("sales_invoices.id"), nullable=True, index=True)
    sales_invoice = db.relationship("SalesInvoice", foreign_keys=[sales_invoice_id], backref="bill_refs")
    purchase_invoice_id = db.Column(db.Integer, db.ForeignKey("purchase_invoices.id"), nullable=True, index=True)
    purchase_invoice = db.relationship("PurchaseInvoice", foreign_keys=[purchase_invoice_id], backref="bill_refs")
    amount = db.Column(db.Numeric(14, 2, asdecimal=False), nullable=False)
    # Tally ka "Type of Ref": "Agst Ref" (upar wale invoice / bill ke saamne), "New Ref" ya "Advance" (sirf apna naam, kisi bill se juda nahi)
    ref_type = db.Column(db.String(10), nullable=False, default="Agst Ref", server_default="Agst Ref")
    ref_name = db.Column(db.String(40), nullable=True)
    due_date = db.Column(db.Date, nullable=True)                                # sirf New Ref


# 7.6 Cheque Register: Payment / Receipt / Contra voucher ke bank ledger ka cheque number aur cheque ki date (Tally ka "Bank Allocations").
# Ek voucher me ek hi bank ledger ka ek cheque. Voucher cancel / delete ho to row bachti hai, register status se dikhata hai.
class VoucherInstrument(db.Model):
    __tablename__ = "voucher_instruments"

    id = db.Column(db.Integer, primary_key=True)
    voucher_id = db.Column(db.Integer, db.ForeignKey("vouchers.id"), nullable=False, unique=True)
    voucher = db.relationship("Voucher", backref=db.backref("instrument", uselist=False))
    ledger_id = db.Column(db.Integer, db.ForeignKey("ledgers.id"), nullable=False, index=True)       # kaunsa bank ledger
    ledger = db.relationship("Ledger", foreign_keys=[ledger_id])
    instrument_no = db.Column(db.String(20), nullable=False)
    instrument_date = db.Column(db.Date, nullable=True)                         # khaali = voucher ki date; aage ki date = post-dated cheque


def posted_ref_total(refs):
    # Posted (Reversed nahi) voucher ke refs ka jod, rupee me
    return round(sum(float(r.amount) for r in refs if r.voucher is not None and r.voucher.status == "Posted"), 2)


@event.listens_for(Voucher, "before_delete")
def _voucher_no_delete(mapper, connection, target):
    raise RuntimeError("Vouchers are never deleted. Reverse the voucher instead.")


# ======================= Material issue (RM store se production / WIP ko) =======================
class MaterialIssue(CreatedAtMixin, db.Model):
    # Released production order ke liye RM store se WIP me dena. Draft -> Posted (stock tab badalta hai) -> Cancelled.
    __tablename__ = "material_issues"

    id = db.Column(db.Integer, primary_key=True)
    issue_no = db.Column(db.String(20), unique=True, nullable=False)

    production_order_id = db.Column(db.Integer, db.ForeignKey("production_orders.id"), nullable=False)
    production_order = db.relationship("ProductionOrder", foreign_keys=[production_order_id], backref="issues")

    issue_date = db.Column(db.Date, nullable=False)
    status = db.Column(db.String(20), default="Draft", nullable=False)
    remarks = db.Column(db.String(255), nullable=True)
    is_deleted = db.Column(db.Boolean, default=False, nullable=False)
    issued_by = db.Column(db.String(60), nullable=True)      # store se kisne diya (slip par)
    received_by = db.Column(db.String(60), nullable=True)    # production me kisne liya
    # W2 "zimmedar" (U4): dropdown se chuna user; upar wala text column uska naam-snapshot hai (print / purane rows ke liye)
    issued_by_user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=True)
    issued_by_user = db.relationship("User", foreign_keys="MaterialIssue.issued_by_user_id")
    received_by_user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=True)
    received_by_user = db.relationship("User", foreign_keys="MaterialIssue.received_by_user_id")
    # --- kaun ne kiya (W1, login user se apne aap; purane rows NULL) ---
    created_by_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=True)
    created_by = db.relationship("User", foreign_keys="MaterialIssue.created_by_id")
    cancelled_by_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=True)
    cancelled_by = db.relationship("User", foreign_keys="MaterialIssue.cancelled_by_id")



class MaterialIssueLine(CreatedAtMixin, db.Model):
    # Ek line = ek RM lot ka kitna hissa diya gaya (traceability: kaun sa lot kis production order me gaya)
    __tablename__ = "material_issue_lines"

    id = db.Column(db.Integer, primary_key=True)
    issue_id = db.Column(db.Integer, db.ForeignKey("material_issues.id"), nullable=False)
    issue = db.relationship("MaterialIssue", foreign_keys=[issue_id], backref="lines")

    # Production order ki kaun si requirement line ke liye (issued qty isi se ginti hai)
    production_order_line_id = db.Column(db.Integer, db.ForeignKey("production_order_lines.id"), nullable=False)
    production_order_line = db.relationship("ProductionOrderLine", foreign_keys=[production_order_line_id], backref="issue_lines")

    raw_material_id = db.Column(db.Integer, db.ForeignKey("raw_materials.id"), nullable=False)
    raw_material = db.relationship("RawMaterial", foreign_keys=[raw_material_id])

    lot_id = db.Column(db.Integer, db.ForeignKey("stock_lots.id"), nullable=False)
    lot = db.relationship("StockLot", foreign_keys=[lot_id])

    qty = db.Column(db.Float, nullable=False)

    @property
    def returned_qty(self):
        # Is lot line ka jitna maal production se store me wapas aa chuka (sirf Posted returns)
        total = 0
        for return_line in self.return_lines:
            ret = return_line.material_return
            if ret.is_deleted or ret.status != "Posted":
                continue
            total += return_line.qty
        return round(total, 4)

    @property
    def returnable_qty(self):
        # Abhi bhi WIP me jo wapas ho sakta hai (issue Posted ho tabhi)
        if self.issue.is_deleted or self.issue.status != "Posted":
            return 0
        return max(round(self.qty - self.returned_qty, 4), 0)

    @property
    def summary(self):
        # View panel (JS) ke liye
        material = self.raw_material
        return {"material": (material.code + " " + material.name) if material else "",
                "lot": self.lot.lot_code if self.lot else "",
                "batch": self.lot.vendor_batch_no if self.lot else "",
                "qty": self.qty,
                "unit": material.base_unit.code if material and material.base_unit else ""}



class MaterialReturn(CreatedAtMixin, db.Model):
    # Production (WIP) se bacha / galat material store me wapas. Ek return = ek production order, lot-wise lines.
    # Posted (stock turant badalta hai) -> Cancelled (ulti rows, sirf tab jab maal store me abhi maujood ho).
    __tablename__ = "material_returns"

    id = db.Column(db.Integer, primary_key=True)
    return_no = db.Column(db.String(20), unique=True, nullable=False)

    production_order_id = db.Column(db.Integer, db.ForeignKey("production_orders.id"), nullable=False)
    production_order = db.relationship("ProductionOrder", foreign_keys=[production_order_id], backref="returns")

    return_date = db.Column(db.Date, nullable=False)
    reason = db.Column(db.String(60), nullable=False)
    status = db.Column(db.String(20), default="Posted", nullable=False)
    remarks = db.Column(db.String(255), nullable=True)
    returned_by = db.Column(db.String(60), nullable=True)
    # W2 "zimmedar" (U4): dropdown se chuna user; upar wala text column uska naam-snapshot hai (print / purane rows ke liye)
    returned_by_user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=True)
    returned_by_user = db.relationship("User", foreign_keys="MaterialReturn.returned_by_user_id")
    is_deleted = db.Column(db.Boolean, default=False, nullable=False)
    # --- kaun ne kiya (W1, login user se apne aap; purane rows NULL) ---
    created_by_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=True)
    created_by = db.relationship("User", foreign_keys="MaterialReturn.created_by_id")
    cancelled_by_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=True)
    cancelled_by = db.relationship("User", foreign_keys="MaterialReturn.cancelled_by_id")



class MaterialWriteOff(CreatedAtMixin, db.Model):
    # Production ko diya hua maal jo na use hua na wapas mila (jaise 80 khali spool kho gaye): "missing" likha jaata hai (client meeting 2, #14).
    # Qty line ki used_qty me jud jaati hai, isliye output par ye WIP se consume hoti hai (cost FG me jaati hai) aur Consumption variance me dikhti hai.
    # Yahan sirf record: kisne likha, kyun, kitna (mismatch list ke liye).
    __tablename__ = "material_write_offs"

    id = db.Column(db.Integer, primary_key=True)
    production_order_id = db.Column(db.Integer, db.ForeignKey("production_orders.id"), nullable=False)
    production_order = db.relationship("ProductionOrder", foreign_keys=[production_order_id], backref="write_offs")
    order_line_id = db.Column(db.Integer, db.ForeignKey("production_order_lines.id"), nullable=False)
    order_line = db.relationship("ProductionOrderLine", foreign_keys=[order_line_id], backref="write_offs")
    raw_material_id = db.Column(db.Integer, db.ForeignKey("raw_materials.id"), nullable=False)
    raw_material = db.relationship("RawMaterial", foreign_keys=[raw_material_id])
    qty = db.Column(db.Float, nullable=False)
    reason = db.Column(db.String(255), nullable=False)
    written_off_by = db.Column(db.String(60), nullable=False)
    # W2 "zimmedar" (U4): dropdown se chuna user; upar wala text column uska naam-snapshot hai (print / purane rows ke liye)
    written_off_by_user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=True)
    written_off_by_user = db.relationship("User", foreign_keys="MaterialWriteOff.written_off_by_user_id")
    write_off_date = db.Column(db.Date, nullable=False)
    # --- kaun ne kiya (W1, login user se apne aap; purane rows NULL) ---
    created_by_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=True)
    created_by = db.relationship("User", foreign_keys="MaterialWriteOff.created_by_id")



class MaterialReturnLine(CreatedAtMixin, db.Model):
    # Kis issue line (yaani kis lot) ka kitna hissa wapas aaya
    __tablename__ = "material_return_lines"

    id = db.Column(db.Integer, primary_key=True)
    return_id = db.Column(db.Integer, db.ForeignKey("material_returns.id"), nullable=False)
    material_return = db.relationship("MaterialReturn", foreign_keys=[return_id], backref="lines")

    issue_line_id = db.Column(db.Integer, db.ForeignKey("material_issue_lines.id"), nullable=False)
    issue_line = db.relationship("MaterialIssueLine", foreign_keys=[issue_line_id], backref="return_lines")

    raw_material_id = db.Column(db.Integer, db.ForeignKey("raw_materials.id"), nullable=False)
    raw_material = db.relationship("RawMaterial", foreign_keys=[raw_material_id])
    lot_id = db.Column(db.Integer, db.ForeignKey("stock_lots.id"), nullable=False)
    lot = db.relationship("StockLot", foreign_keys=[lot_id])
    qty = db.Column(db.Float, nullable=False)

    @property
    def summary(self):
        material = self.raw_material
        return {"material": (material.code + " " + material.name) if material else "",
                "lot": self.lot.lot_code if self.lot else "", "batch": self.lot.vendor_batch_no if self.lot else "",
                "qty": self.qty, "unit": material.base_unit.code if material and material.base_unit else ""}


# ======================= Stock transfer (warehouse se warehouse) =======================
class StockTransfer(CreatedAtMixin, db.Model):
    # Draft -> In transit (Dispatch: maal source se nikla) -> Received (destination me aaya). Cancel sirf Draft / In transit par.
    __tablename__ = "stock_transfers"

    id = db.Column(db.Integer, primary_key=True)
    transfer_no = db.Column(db.String(20), unique=True, nullable=False)
    transfer_date = db.Column(db.Date, nullable=False)

    from_warehouse_id = db.Column(db.Integer, db.ForeignKey("warehouses.id"), nullable=False)
    from_warehouse = db.relationship("Warehouse", foreign_keys=[from_warehouse_id])
    to_warehouse_id = db.Column(db.Integer, db.ForeignKey("warehouses.id"), nullable=False)
    to_warehouse = db.relationship("Warehouse", foreign_keys=[to_warehouse_id])

    status = db.Column(db.String(20), default="Draft", nullable=False)
    vehicle_no = db.Column(db.String(30), nullable=True)
    eway_bill_no = db.Column(db.String(30), nullable=True)      # alag GSTIN ki branch ke beech zaroori
    remarks = db.Column(db.String(255), nullable=True)
    # W1 "kisne kiya" (U2): login user se apne aap bharta hai; purane rows me NULL (list me "—")
    created_by_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=True)
    created_by = db.relationship("User", foreign_keys="StockTransfer.created_by_id")
    dispatched_by_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=True)
    dispatched_by = db.relationship("User", foreign_keys="StockTransfer.dispatched_by_id")
    received_by_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=True)
    received_by = db.relationship("User", foreign_keys="StockTransfer.received_by_id")
    cancelled_by_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=True)
    cancelled_by = db.relationship("User", foreign_keys="StockTransfer.cancelled_by_id")
    is_deleted = db.Column(db.Boolean, default=False, nullable=False)

    @property
    def needs_eway(self):
        # Dono branch ke GSTIN alag hon to E-Way Bill chahiye (spec 6.2). Same branch / same GSTIN = nahi.
        a = self.from_warehouse.branch if self.from_warehouse else None
        b = self.to_warehouse.branch if self.to_warehouse else None
        if a is None or b is None or a.id == b.id:
            return False
        return (a.gstin or "") != (b.gstin or "")


class StockTransferLine(CreatedAtMixin, db.Model):
    __tablename__ = "stock_transfer_lines"

    id = db.Column(db.Integer, primary_key=True)
    transfer_id = db.Column(db.Integer, db.ForeignKey("stock_transfers.id"), nullable=False)
    transfer = db.relationship("StockTransfer", foreign_keys=[transfer_id], backref="lines")

    lot_id = db.Column(db.Integer, db.ForeignKey("stock_lots.id"), nullable=False)
    lot = db.relationship("StockLot", foreign_keys=[lot_id])
    qty = db.Column(db.Float, nullable=False)
    # Dispatch ke waqt lot ki value (transit me bhi value dikhe, aur Receive par wahi value destination me jaye)
    value = db.Column(db.Float, nullable=True)

    @property
    def summary(self):
        lot = self.lot
        material = lot.raw_material if lot else None
        unit = lot.unit_code if lot else ""
        return {"material": material.name if material else "", "lot": lot.lot_code if lot else "",
                "batch": lot.vendor_batch_no if lot else "", "qty": self.qty, "unit": unit}


# ======================= Stock adjustment (gina hua vs system; found / damaged) =======================
class AdjustmentReason(CreatedAtMixin, db.Model):
    # Adjustment ki wajah ki list (code me fixed nahi, database se)
    __tablename__ = "adjustment_reasons"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), unique=True, nullable=False)
    is_active = db.Column(db.Boolean, default=True, nullable=False)
    is_deleted = db.Column(db.Boolean, default=False, nullable=False)


class StockAdjustment(CreatedAtMixin, db.Model):
    # Draft -> Pending approval -> Posted (approve karte hi stock badalta hai) ; Cancel sirf Draft / Pending par.
    __tablename__ = "stock_adjustments"

    id = db.Column(db.Integer, primary_key=True)
    adj_no = db.Column(db.String(20), unique=True, nullable=False)
    adj_date = db.Column(db.Date, nullable=False)
    adj_type = db.Column(db.String(20), nullable=False)          # increase / decrease / audit

    warehouse_id = db.Column(db.Integer, db.ForeignKey("warehouses.id"), nullable=False)
    warehouse = db.relationship("Warehouse", foreign_keys=[warehouse_id])
    reason_id = db.Column(db.Integer, db.ForeignKey("adjustment_reasons.id"), nullable=False)
    reason = db.relationship("AdjustmentReason", foreign_keys=[reason_id])

    status = db.Column(db.String(20), default="Draft", nullable=False)
    remarks = db.Column(db.String(255), nullable=True)
    approval_note = db.Column(db.String(255), nullable=True)
    # W1 "kisne kiya" (U2): login user se apne aap bharta hai; purane rows me NULL (list me "—")
    created_by_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=True)
    created_by = db.relationship("User", foreign_keys="StockAdjustment.created_by_id")
    submitted_by_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=True)
    submitted_by = db.relationship("User", foreign_keys="StockAdjustment.submitted_by_id")
    approved_by_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=True)
    approved_by = db.relationship("User", foreign_keys="StockAdjustment.approved_by_id")
    cancelled_by_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=True)
    cancelled_by = db.relationship("User", foreign_keys="StockAdjustment.cancelled_by_id")
    is_deleted = db.Column(db.Boolean, default=False, nullable=False)

    @property
    def net_qty(self):
        # Post ke baad asli farak; pehle sirf likhi hui qty (increase +, decrease -, audit me abhi pata nahi)
        total = 0
        for line in self.lines:
            total += line.delta if line.delta is not None else 0
        return round(total, 4)


class StockAdjustmentLine(CreatedAtMixin, db.Model):
    __tablename__ = "stock_adjustment_lines"

    id = db.Column(db.Integer, primary_key=True)
    adjustment_id = db.Column(db.Integer, db.ForeignKey("stock_adjustments.id"), nullable=False)
    adjustment = db.relationship("StockAdjustment", foreign_keys=[adjustment_id], backref="lines")

    lot_id = db.Column(db.Integer, db.ForeignKey("stock_lots.id"), nullable=False)
    lot = db.relationship("StockLot", foreign_keys=[lot_id])

    # increase / decrease me: kitna jodna / ghatana (positive). audit me: gina hua qty (counted).
    entered_qty = db.Column(db.Float, nullable=False)
    # Post ke waqt nikalta hai: +jod / -ghata. Audit me counted - book.
    delta = db.Column(db.Float, nullable=True)
    book_qty = db.Column(db.Float, nullable=True)                # post ke waqt system me kitna tha

    @property
    def summary(self):
        lot = self.lot
        material = lot.raw_material if lot else None
        unit = lot.unit_code if lot else ""
        return {"material": material.name if material else "", "lot": lot.lot_code if lot else "",
                "entered": self.entered_qty, "book": self.book_qty, "delta": self.delta, "unit": unit}



# ======================= Opening stock (software shuru hone se pehle ka maal) =======================
class OpeningStock(CreatedAtMixin, db.Model):
    # Ek warehouse ka shuruaati stock: Draft -> Posted (stock ledger me OPENING rows) -> Cancelled (sirf jab maal chheda na gaya ho)
    __tablename__ = "opening_stocks"

    id = db.Column(db.Integer, primary_key=True)
    opening_no = db.Column(db.String(20), unique=True, nullable=False)
    as_of_date = db.Column(db.Date, nullable=False)              # kis tareekh ka stock

    warehouse_id = db.Column(db.Integer, db.ForeignKey("warehouses.id"), nullable=False)
    warehouse = db.relationship("Warehouse", foreign_keys=[warehouse_id])

    status = db.Column(db.String(20), default="Draft", nullable=False)
    remarks = db.Column(db.String(255), nullable=True)
    # W1 "kisne kiya" (U2): login user se apne aap bharta hai; purane rows me NULL (list me "—")
    created_by_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=True)
    created_by = db.relationship("User", foreign_keys="OpeningStock.created_by_id")
    posted_by_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=True)
    posted_by = db.relationship("User", foreign_keys="OpeningStock.posted_by_id")
    cancelled_by_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=True)
    cancelled_by = db.relationship("User", foreign_keys="OpeningStock.cancelled_by_id")
    is_deleted = db.Column(db.Boolean, default=False, nullable=False)


class OpeningStockLine(CreatedAtMixin, db.Model):
    __tablename__ = "opening_stock_lines"

    id = db.Column(db.Integer, primary_key=True)
    opening_id = db.Column(db.Integer, db.ForeignKey("opening_stocks.id"), nullable=False)
    opening = db.relationship("OpeningStock", foreign_keys=[opening_id], backref="lines")

    raw_material_id = db.Column(db.Integer, db.ForeignKey("raw_materials.id"), nullable=False)
    raw_material = db.relationship("RawMaterial", foreign_keys=[raw_material_id])
    qty = db.Column(db.Float, nullable=False)
    unit_cost = db.Column(db.Float, nullable=False)               # per unit bhaav (value = qty x unit_cost)
    batch_no = db.Column(db.String(30), nullable=True)
    # Post hone par banaya gaya lot
    lot_id = db.Column(db.Integer, db.ForeignKey("stock_lots.id"), nullable=True)
    lot = db.relationship("StockLot", foreign_keys=[lot_id])

    @property
    def summary(self):
        material = self.raw_material
        return {"material": (material.code + " " + material.name) if material else "", "qty": self.qty,
                "unit": material.base_unit.code if material and material.base_unit else "",
                "cost": self.unit_cost, "batch": self.batch_no or "", "lot": self.lot.lot_code if self.lot else ""}



class ProductRoutingStage(CreatedAtMixin, db.Model):
    # Product ka default routing: ye product kaun-kaun se work stages se guzarta hai (jaise Soldering wire: Flux prep -> Melting -> ... -> Packing).
    # Stage ka order Work Stage master ke sort_order se tay hota hai. Production Order ye list copy kar leta hai (recipe ki tarah).
    __tablename__ = "product_routing_stages"

    id = db.Column(db.Integer, primary_key=True)
    product_id = db.Column(db.Integer, db.ForeignKey("products.id"), nullable=False)
    product = db.relationship("Product", foreign_keys=[product_id], backref="routing_stages")
    work_stage_id = db.Column(db.Integer, db.ForeignKey("work_stage.id"), nullable=False)
    work_stage = db.relationship("WorkStage", foreign_keys=[work_stage_id])

    __table_args__ = (db.UniqueConstraint("product_id", "work_stage_id", name="uq_product_routing_stage"),)



class MeltGroup(CreatedAtMixin, db.Model):
    # C9 phase 2: ek melt (furnace ki ek chal) = ek heat number. Same alloy ke kai orders ke Melting stages ek group me jud sakte hain (members),
    # wo saath start hote hain, saath hold / resume hote hain, aur ek hi lab test / TC unsabhi par lagta hai. Har melt (akele order ka bhi) ko heat no milta hai.
    __tablename__ = "melt_groups"

    id = db.Column(db.Integer, primary_key=True)
    heat_no = db.Column(db.String(20), unique=True, nullable=False)          # HT-2026-001
    work_stage_id = db.Column(db.Integer, db.ForeignKey("work_stage.id"), nullable=False)
    work_stage = db.relationship("WorkStage", foreign_keys=[work_stage_id])


class ProductionOrderStage(CreatedAtMixin, db.Model):
    # Order ka routing: us din ke stages ki copy (product ka routing badle to purana order nahi badlega) + unka planned time
    __tablename__ = "production_order_stages"

    id = db.Column(db.Integer, primary_key=True)
    production_order_id = db.Column(db.Integer, db.ForeignKey("production_orders.id"), nullable=False)
    production_order = db.relationship("ProductionOrder", foreign_keys=[production_order_id],
                                       backref=db.backref("stages", order_by="ProductionOrderStage.sort_order"))
    work_stage_id = db.Column(db.Integer, db.ForeignKey("work_stage.id"), nullable=False)
    work_stage = db.relationship("WorkStage", foreign_keys=[work_stage_id])
    stage_name = db.Column(db.String(100), nullable=False)
    sort_order = db.Column(db.Integer, default=0, nullable=False)
    # C9 phase 2: Melting stage kis melt (heat number) ka hissa hai. Khaali = abhi koi melt nahi (Start par apne aap banta hai)
    melt_group_id = db.Column(db.Integer, db.ForeignKey("melt_groups.id"), nullable=True)
    melt_group = db.relationship("MeltGroup", foreign_keys=[melt_group_id], backref=db.backref("stages", order_by="ProductionOrderStage.id"))

    capacity_per_hour = db.Column(db.Float, nullable=True)       # chune hue machines ka jod, KG / hr
    daily_capacity = db.Column(db.Float, nullable=True)          # KG / din
    planned_hours = db.Column(db.Float, nullable=True)
    planned_days = db.Column(db.Float, nullable=True)
    # Is stage ka din-wise window (Sunday chhod ke). Machine clash isi se pakda jaata hai.
    start_date = db.Column(db.Date, nullable=True)
    end_date = db.Column(db.Date, nullable=True)

    # Routing tracker: asli kaam ka record (Pending -> In progress -> Done). Stage kabhi delete nahi hota; history yahin rehti hai.
    status = db.Column(db.String(12), default="Pending", server_default="Pending", nullable=False)
    started_at = db.Column(db.DateTime, nullable=True)       # IST (naive)
    completed_at = db.Column(db.DateTime, nullable=True)
    operator = db.Column(db.String(60), nullable=True)
    # W2 "zimmedar" (U4): dropdown se chuna user; upar wala text column uska naam-snapshot hai (print / purane rows ke liye)
    operator_user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=True)
    operator_user = db.relationship("User", foreign_keys="ProductionOrderStage.operator_user_id")
    qty_in = db.Column(db.Float, nullable=True)              # KG jo is stage me aaya (pichhle stage ka out; pehle stage me batch KG)
    qty_out = db.Column(db.Float, nullable=True)             # KG jo ye stage poora karke aage gaya
    scrap_qty = db.Column(db.Float, nullable=True)           # KG jo is stage me kharab hua
    # Scrap kis tarah ka aur kaisa: "Saleable" = Scrap warehouse me jaayega (output par), "Process loss" = chhota nuksaan, stock nahi banta
    scrap_type_id = db.Column(db.Integer, db.ForeignKey("scrap_types.id"), nullable=True)
    scrap_type = db.relationship("ScrapType", foreign_keys=[scrap_type_id])
    scrap_kind = db.Column(db.String(12), default="Saleable", server_default="Saleable", nullable=False)
    notes = db.Column(db.String(255), nullable=True)
    # Operator ne complete par asli kaam ke ghante likhe ho (stage do baar chala, beech me ruka) to wahi; warna start se end tak
    work_hours = db.Column(db.Float, nullable=True)
    # Billet (lattha) wale stage me: kitne lattha bane, ek lattha kitne KG ka (us waqt ka), aur scrap ka proof photo (uploads ke andar ka path)
    billet_count = db.Column(db.Integer, nullable=True)
    billet_weight = db.Column(db.Float, nullable=True)
    scrap_photo = db.Column(db.String(255), nullable=True)
    # Hold (lights gayi / machine kharab / QC): status "On hold" me timer ruk jaata hai. hold_minutes = ab tak ruke hue kul minute (pichhle holds ke),
    # held_at = abhi wala hold kab laga (None = hold nahi), hold_reason = abhi wali wajah.
    held_at = db.Column(db.DateTime, nullable=True)
    hold_reason = db.Column(db.String(120), nullable=True)
    hold_minutes = db.Column(db.Float, default=0, server_default="0", nullable=False)
    # --- kaun ne kiya (W1, login user se apne aap; purane rows NULL) ---
    started_by_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=True)
    started_by = db.relationship("User", foreign_keys="ProductionOrderStage.started_by_id")
    completed_by_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=True)
    completed_by = db.relationship("User", foreign_keys="ProductionOrderStage.completed_by_id")


    def worked_seconds(self, now):
        # Machine ne asal me kitni der kaam kiya: start se (ab ya finish tak) minus jitni der hold raha. Hold chal raha ho to timer wahi ruka hua dikhta hai.
        if not self.started_at:
            return 0
        end = self.completed_at or (self.held_at if self.held_at else now)
        return max(int((end - self.started_at).total_seconds() - (self.hold_minutes or 0) * 60), 0)

    @property
    def actual_hours(self):
        # Asli lage ghante (start se end tak, hold ka time hata kar). Abhi chal raha ho to start se ab tak nahi — sirf poora hone par
        if self.work_hours is not None and self.completed_at:
            return round(self.work_hours, 2)
        if self.started_at and self.completed_at:
            return round(self.worked_seconds(self.completed_at) / 3600, 2)
        return None


class ProductionOrderStageMachine(CreatedAtMixin, db.Model):
    # Is stage ke liye chuni hui machine (naam aur capacity ki copy, machine master badle to plan na badle)
    __tablename__ = "production_order_stage_machines"

    id = db.Column(db.Integer, primary_key=True)
    stage_id = db.Column(db.Integer, db.ForeignKey("production_order_stages.id"), nullable=False)
    stage = db.relationship("ProductionOrderStage", foreign_keys=[stage_id], backref="machines")
    machine_id = db.Column(db.Integer, db.ForeignKey("machines.id"), nullable=False)
    machine = db.relationship("Machines", foreign_keys=[machine_id])
    machine_name = db.Column(db.String(100), nullable=False)
    capacity_per_hour = db.Column(db.Float, nullable=False)
    hours_per_day = db.Column(db.Float, nullable=False)
    # Routing tracker: plan me thi (True) ya stage chalate waqt kisi doosri machine ko jod diya (False); aur asli me use hui ya nahi
    is_planned = db.Column(db.Boolean, default=True, server_default="1", nullable=False)
    used = db.Column(db.Boolean, default=False, server_default="0", nullable=False)


class ProductionOrderStageMachineChange(CreatedAtMixin, db.Model):
    # Stage Start par machine badli (dusri line ki free machine / kharab machine ki jagah) to purani plan-row yahan likhi jaati hai —
    # taaki history rahe aur "Cancel run" par plan wali machine wapas aa sake. Plan wali row delete hoti hai, par yahan uski copy bachti hai.
    # kind: "assign" = Dashboard se free machine par, "swap" = Routing page ka "Use this machine instead", "left_out" = kharab machine bina badli ke hata di.
    __tablename__ = "production_order_stage_machine_changes"

    id = db.Column(db.Integer, primary_key=True)
    stage_id = db.Column(db.Integer, db.ForeignKey("production_order_stages.id"), nullable=False)
    stage = db.relationship("ProductionOrderStage", foreign_keys=[stage_id], backref="machine_changes")
    from_machine_id = db.Column(db.Integer, db.ForeignKey("machines.id"), nullable=True)
    from_machine_name = db.Column(db.String(100), nullable=True)
    from_capacity_per_hour = db.Column(db.Float, nullable=True)
    from_hours_per_day = db.Column(db.Float, nullable=True)
    to_machine_id = db.Column(db.Integer, db.ForeignKey("machines.id"), nullable=True)
    to_machine_name = db.Column(db.String(100), nullable=True)
    kind = db.Column(db.String(12), nullable=False)
    reason = db.Column(db.String(150), nullable=True)
    changed_at = db.Column(db.DateTime, nullable=False)           # IST (naive), baaki stage times ki tarah
    reverted_at = db.Column(db.DateTime, nullable=True)           # Cancel run par plan wali machine wapas aayi to kab



# ======================= Production output + Finished goods (FG) =======================
class ProductionOutput(CreatedAtMixin, db.Model):
    # Order ke saare stages poore hone par ek baar likhta hai: kitna Good / Rework / Scrap nikla. Post par: RM WIP se "use" ho jaata hai,
    # Good maal FG warehouse me aur Scrap, Scrap warehouse me aata hai, aur order "Completed" ho jaata hai. Posted -> Cancelled (ulti rows).
    __tablename__ = "production_outputs"

    id = db.Column(db.Integer, primary_key=True)
    output_no = db.Column(db.String(20), unique=True, nullable=False)           # OUT-2026-001
    batch_no = db.Column(db.String(30), unique=True, nullable=False)            # BATCH-WS-20261022-001 (FG ka batch)

    production_order_id = db.Column(db.Integer, db.ForeignKey("production_orders.id"), nullable=False)
    production_order = db.relationship("ProductionOrder", foreign_keys=[production_order_id], backref="outputs")

    output_date = db.Column(db.Date, nullable=False)
    good_qty = db.Column(db.Float, nullable=False)                               # order ki unit me (KG / roll ...) — Approved (FG stock)
    review_qty = db.Column(db.Float, default=0, server_default="0", nullable=False)  # Point 3: Review (Hold) stock me gaya qty
    rework_qty = db.Column(db.Float, default=0, nullable=False)                  # abhi sirf record (dobara kaam ke liye); stock nahi banta
    scrap_qty = db.Column(db.Float, default=0, nullable=False)                   # saleable scrap (Scrap warehouse me jaata hai)
    loss_qty = db.Column(db.Float, default=0, server_default="0", nullable=False)  # process loss: sirf record, stock nahi
    total_value = db.Column(db.Float, default=0, nullable=False)                 # WIP se use hue RM ki kul value (Rs)
    unit_cost = db.Column(db.Float, default=0, nullable=False)                   # total_value / good_qty
    recorded_by = db.Column(db.String(60), nullable=True)
    # W2 "zimmedar" (U4): dropdown se chuna user; upar wala text column uska naam-snapshot hai (print / purane rows ke liye)
    recorded_by_user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=True)
    recorded_by_user = db.relationship("User", foreign_keys="ProductionOutput.recorded_by_user_id")
    remarks = db.Column(db.String(255), nullable=True)
    status = db.Column(db.String(12), default="Posted", nullable=False)
    is_deleted = db.Column(db.Boolean, default=False, nullable=False)
    # Consumption variance ka review (kisne dekha, kab, kya note)
    reviewed_at = db.Column(db.DateTime, nullable=True)
    reviewed_by = db.Column(db.String(60), nullable=True)
    review_note = db.Column(db.String(255), nullable=True)
    # Fixed cost (client meeting 2, #1): mahine ka fixed kharcha per KG, output record hote waqt is batch par freeze ho jaata hai.
    # basis: NULL = fixed cost set nahi tha (sirf material cost), "Approx" = estimate, "Final" = mahina finalize hone ke baad ka asli rate.
    # Stock valuation (FGBatch / FGMovement unit_cost) sirf material cost par rehti hai; product cost = material + fixed Costing page me dikhti hai.
    fixed_cost_per_kg = db.Column(db.Float, default=0, server_default="0", nullable=False)
    fixed_cost_total = db.Column(db.Float, default=0, server_default="0", nullable=False)
    fixed_cost_basis = db.Column(db.String(8), nullable=True)
    # --- kaun ne kiya (W1, login user se apne aap; purane rows NULL) ---
    created_by_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=True)
    created_by = db.relationship("User", foreign_keys="ProductionOutput.created_by_id")
    cancelled_by_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=True)
    cancelled_by = db.relationship("User", foreign_keys="ProductionOutput.cancelled_by_id")
    reviewed_by_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=True)
    reviewed_by_user = db.relationship("User", foreign_keys="ProductionOutput.reviewed_by_id")



class FixedCostPeriod(CreatedAtMixin, db.Model):
    # Mahine ka estimated fixed kharcha (salary, kiraya, light...) jo effective_from tareekh se lagu hota hai. Badalna ho to NAYI row jodte hain;
    # purani rows aur purane batch ki cost kabhi nahi badalti (client: "jis tareekh se badla wahin se nayi costing").
    __tablename__ = "fixed_cost_periods"

    id = db.Column(db.Integer, primary_key=True)
    effective_from = db.Column(db.Date, nullable=False)
    monthly_amount = db.Column(db.Float, nullable=False)
    working_days = db.Column(db.Integer, nullable=False)          # din ka kharcha = monthly_amount / working_days
    note = db.Column(db.String(255), nullable=True)


class MachineExtraHours(CreatedAtMixin, db.Model):
    # C10: kisi ek din machine ke extra ghante (raat ki shift). Machine ka normal hours_per_day nahi badalta; scheduler sirf us tareekh ko lamba maanta hai.
    # Row delete nahi hoti: extra_hours 0 kar do to wo din wapas normal ho jaata hai.
    __tablename__ = "machine_extra_hours"
    __table_args__ = (db.UniqueConstraint("machine_id", "work_date", name="uq_machine_extra_hours_day"),)

    id = db.Column(db.Integer, primary_key=True)
    machine_id = db.Column(db.Integer, db.ForeignKey("machines.id"), nullable=False)
    machine = db.relationship("Machines")
    work_date = db.Column(db.Date, nullable=False)
    extra_hours = db.Column(db.Float, nullable=False, default=0)
    reason = db.Column(db.String(120), nullable=True)
    set_by = db.Column(db.String(60), nullable=True)
    # --- kaun ne kiya (W1, login user se apne aap; purane rows NULL) ---
    set_by_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=True)
    set_by_user = db.relationship("User", foreign_keys="MachineExtraHours.set_by_id")



class FixedCostMonth(CreatedAtMixin, db.Model):
    # Mahina finalize: asli (final) fixed kharcha, us mahine ke total good KG se bhaga = final per KG. Ek mahina ek baar hi finalize hota hai.
    __tablename__ = "fixed_cost_months"

    id = db.Column(db.Integer, primary_key=True)
    month_start = db.Column(db.Date, unique=True, nullable=False)  # mahine ki pehli tareekh
    final_amount = db.Column(db.Float, nullable=False)
    total_kg = db.Column(db.Float, nullable=False)
    final_per_kg = db.Column(db.Float, nullable=False)
    finalized_at = db.Column(db.DateTime, default=utc_now, nullable=True)


# ======================= Point 7 (client meeting 3): Fixed cost ki category-wise baant =======================
class FixedCostCategory(CreatedAtMixin, db.Model):
    # Fixed cost ki category master (Rent, Salary, Light Bill...). Hard delete nahi — band karne ke liye is_active = False (purani rows ke reference bane rahte hain).
    __tablename__ = "fixed_cost_categories"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(60), unique=True, nullable=False)
    sort_order = db.Column(db.Integer, default=0, server_default="0", nullable=False)
    is_active = db.Column(db.Boolean, default=True, server_default="1", nullable=False)


class FixedCostPeriodLine(CreatedAtMixin, db.Model):
    # Estimate ki ek category ki rakam. FixedCostPeriod.monthly_amount = in sab rows ka total (purani period rows jin me ye lines nahi, ek lump-sum hain).
    __tablename__ = "fixed_cost_period_lines"

    id = db.Column(db.Integer, primary_key=True)
    period_id = db.Column(db.Integer, db.ForeignKey("fixed_cost_periods.id"), nullable=False)
    period = db.relationship("FixedCostPeriod", backref=db.backref("lines", order_by="FixedCostPeriodLine.id"))
    category_id = db.Column(db.Integer, db.ForeignKey("fixed_cost_categories.id"), nullable=False)
    category = db.relationship("FixedCostCategory")
    amount = db.Column(db.Float, nullable=False)


class FixedCostMonthLine(CreatedAtMixin, db.Model):
    # Finalize ke waqt ki ek category ki asli rakam. FixedCostMonth.final_amount = in sab ka total. Agle mahine ke liye carry forward yahin se aata hai.
    __tablename__ = "fixed_cost_month_lines"

    id = db.Column(db.Integer, primary_key=True)
    month_id = db.Column(db.Integer, db.ForeignKey("fixed_cost_months.id"), nullable=False)
    month = db.relationship("FixedCostMonth", backref=db.backref("lines", order_by="FixedCostMonthLine.id"))
    category_id = db.Column(db.Integer, db.ForeignKey("fixed_cost_categories.id"), nullable=False)
    category = db.relationship("FixedCostCategory")
    amount = db.Column(db.Float, nullable=False)


class AppSetting(CreatedAtMixin, db.Model):
    # Chhoti app-wide settings (key -> value text). Abhi: costing ka cost-increase alert limit (Rs per KG).
    __tablename__ = "app_settings"

    id = db.Column(db.Integer, primary_key=True)
    key = db.Column(db.String(60), unique=True, nullable=False)
    value = db.Column(db.String(255), nullable=True)


class FGBatch(CreatedAtMixin, db.Model):
    # Ek batch = ek output ka Good maal (kind "FG") ya Scrap (kind "SCRAP"). Qty ka balance FGMovement ke SUM se, yahan store nahi.
    __tablename__ = "fg_batches"

    id = db.Column(db.Integer, primary_key=True)
    batch_no = db.Column(db.String(34), unique=True, nullable=False)
    kind = db.Column(db.String(8), default="FG", nullable=False)
    product_id = db.Column(db.Integer, db.ForeignKey("products.id"), nullable=False)
    product = db.relationship("Product", foreign_keys=[product_id])
    production_order_id = db.Column(db.Integer, db.ForeignKey("production_orders.id"), nullable=False)
    production_order = db.relationship("ProductionOrder", foreign_keys=[production_order_id])
    output_id = db.Column(db.Integer, db.ForeignKey("production_outputs.id"), nullable=False)
    output = db.relationship("ProductionOutput", foreign_keys=[output_id], backref="batches")
    mfg_date = db.Column(db.Date, nullable=False)
    unit_cost = db.Column(db.Float, default=0, nullable=False)

    # Rack (client change #10): FG warehouse ke andar batch kis rack me rakha hai. Optional; Scrap batch aur purane batch me khaali.
    rack_id = db.Column(db.Integer, db.ForeignKey("racks.id"), nullable=True)
    rack = db.relationship("Rack", foreign_keys=[rack_id])

    @property
    def balance(self):
        row = db.session.query(db.func.coalesce(db.func.sum(FGMovement.qty), 0), db.func.coalesce(db.func.sum(FGMovement.value), 0)).filter(
            FGMovement.batch_id == self.id).one()
        return round(row[0], 4), round(row[1], 2)

    @property
    def unit_code(self):
        return self.product.base_unit.code if self.product and self.product.base_unit else ""


class FGMovement(CreatedAtMixin, db.Model):
    # FG / Scrap stock ki ledger (RM ki stock_movements jaisi): signed qty + value, kabhi UPDATE / DELETE nahi, galti = ulti row.
    __tablename__ = "fg_movements"

    id = db.Column(db.Integer, primary_key=True)
    batch_id = db.Column(db.Integer, db.ForeignKey("fg_batches.id"), nullable=False)
    batch = db.relationship("FGBatch", foreign_keys=[batch_id], backref="movements")
    warehouse_id = db.Column(db.Integer, db.ForeignKey("warehouses.id"), nullable=False)
    warehouse = db.relationship("Warehouse", foreign_keys=[warehouse_id])
    movement_date = db.Column(db.Date, nullable=False)
    movement_type = db.Column(db.String(20), nullable=False)                      # OUTPUT_IN, DISPATCH (Sales challan, qty minus)
    qty = db.Column(db.Float, nullable=False)
    value = db.Column(db.Float, default=0, nullable=False)
    ref_type = db.Column(db.String(12), nullable=False)
    ref_id = db.Column(db.Integer, nullable=False)
    ref_no = db.Column(db.String(30), nullable=True)
    reverses_movement_id = db.Column(db.Integer, db.ForeignKey("fg_movements.id"), nullable=True, unique=True)
    note = db.Column(db.String(255), nullable=True)


@event.listens_for(FGMovement, "before_update")
def _fg_movement_no_update(mapper, connection, target):
    raise RuntimeError("FG stock rows are never edited. Add a reversing row instead.")


@event.listens_for(FGMovement, "before_delete")
def _fg_movement_no_delete(mapper, connection, target):
    raise RuntimeError("FG stock rows are never deleted. Add a reversing row instead.")



class ScrapType(CreatedAtMixin, db.Model):
    # Scrap ki kisme (Metal slag, Burnt flux ...) — dropdown database se (CLAUDE.md rule: koi hardcoded list nahi). Soft-delete / inactive.
    __tablename__ = "scrap_types"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(60), unique=True, nullable=False)
    is_active = db.Column(db.Boolean, default=True, nullable=False)
    is_deleted = db.Column(db.Boolean, default=False, nullable=False)


class StageLabQC(CreatedAtMixin, db.Model):
    # In-process Lab QC: stage (jaise Melting) ke baad sample lab me. Har round ek row (Fail -> material add -> dobara test). Kabhi delete nahi.
    # Pass round par TC (Test Certificate) file zaroori; wo order / lot ke saath hamesha juda rehta hai.
    __tablename__ = "stage_lab_qc"

    id = db.Column(db.Integer, primary_key=True)
    stage_id = db.Column(db.Integer, db.ForeignKey("production_order_stages.id"), nullable=False)
    stage = db.relationship("ProductionOrderStage", foreign_keys=[stage_id], backref=db.backref("lab_qcs", order_by="StageLabQC.id"))
    tested_at = db.Column(db.DateTime, nullable=False)
    tested_by = db.Column(db.String(60), nullable=False)
    # W2 "zimmedar" (U4): dropdown se chuna user; upar wala text column uska naam-snapshot hai (print / purane rows ke liye)
    tested_by_user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=True)
    tested_by_user = db.relationship("User", foreign_keys="StageLabQC.tested_by_user_id")
    result = db.Column(db.String(20), nullable=False)            # "Pass" / "Need correction" / "Fail"
    remarks = db.Column(db.String(255), nullable=True)
    tc_file = db.Column(db.String(255), nullable=True)           # UPLOAD_FOLDER ke andar ka relative path (Pass par zaroori)
    # Correction me store se jo extra maal auto-issue hua (client meeting 2, #12): [{material, qty, unit, added_by, reason, issue_no}]
    corrections = db.Column(db.JSON, nullable=True)
    # --- kaun ne kiya (W1, login user se apne aap; purane rows NULL) ---
    created_by_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=True)
    created_by = db.relationship("User", foreign_keys="StageLabQC.created_by_id")
    # Correction run (client meeting 3, point 1): "Need correction" ke baad machine dobara chalti hai — wo EXTRA time stage ke Start / Complete jaise
    # naapte hain: operator "Start correction" dabata hai, kaam khatam hone par "Complete correction". Sirf result = "Need correction" wali row par bharta hai.
    corr_started_at = db.Column(db.DateTime, nullable=True)       # IST (naive), stage.started_at jaisa
    corr_started_by_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=True)
    corr_started_by = db.relationship("User", foreign_keys="StageLabQC.corr_started_by_id")
    corr_completed_at = db.Column(db.DateTime, nullable=True)
    corr_completed_by_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=True)
    corr_completed_by = db.relationship("User", foreign_keys="StageLabQC.corr_completed_by_id")

    @property
    def correction_hours(self):
        # Extra lagi ghante (Start se Complete tak). Abhi chal rahi ho (Complete nahi hui) to None — poora hone par hi ginte hain
        if self.corr_started_at and self.corr_completed_at:
            return round(max((self.corr_completed_at - self.corr_started_at).total_seconds(), 0) / 3600, 2)
        return None



class Rack(CreatedAtMixin, db.Model):
    # Rack master (client change #10): warehouse ke andar ki jagah (A, B, C / 1, 2, 3 ...). Sirf naam, capacity nahi.
    # Baad me GRN aur FG receipt par rack chunna jayega taaki lot / batch hamesha dhoondha ja sake. Delete nahi, sirf is_deleted (soft).
    __tablename__ = "racks"

    id = db.Column(db.Integer, primary_key=True)
    code = db.Column(db.String(20), unique=True, nullable=False)
    name = db.Column(db.String(40), nullable=False)
    warehouse_id = db.Column(db.Integer, db.ForeignKey("warehouses.id"), nullable=False)
    warehouse = db.relationship("Warehouse", foreign_keys=[warehouse_id])
    is_active = db.Column(db.Boolean, default=True, nullable=False)
    is_deleted = db.Column(db.Boolean, default=False, nullable=False)


class ScrapPack(CreatedAtMixin, db.Model):
    # Scrap pack (client change #8): ek din ka scrap (kai orders ke scrap batches) ek bori / drum me, ek barcode (SCP-YYYYMMDD-001) ke saath.
    # Pack khud stock nahi badalta: stock scrap batch (FGBatch kind SCRAP) me hi rehta hai, pack unhe sirf jodta hai. Unpack = soft (is_deleted), batch wapas free.
    __tablename__ = "scrap_packs"

    id = db.Column(db.Integer, primary_key=True)
    pack_no = db.Column(db.String(20), unique=True, nullable=False)
    pack_date = db.Column(db.Date, nullable=False)                 # kis din ka scrap (batch ki mfg_date)
    # W1 "kisne kiya" (U2): login user se apne aap bharta hai; purane rows me NULL (list me "—")
    created_by_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=True)
    created_by = db.relationship("User", foreign_keys="ScrapPack.created_by_id")
    unpacked_by_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=True)
    unpacked_by = db.relationship("User", foreign_keys="ScrapPack.unpacked_by_id")
    is_deleted = db.Column(db.Boolean, default=False, nullable=False)

    @property
    def batches(self):
        return [item.batch for item in self.items]

    @property
    def weight(self):
        # Pack ka vajan = uske batches ka abhi ka balance (live: output cancel / scrap bik jaye to apne aap badalta hai)
        return round(sum(batch.balance[0] for batch in self.batches), 4)


class ScrapPackItem(CreatedAtMixin, db.Model):
    # Pack me kaun sa scrap batch. Ek batch ek chalte (is_deleted nahi) pack me hi ho sakta hai (routes.py me jaanch).
    __tablename__ = "scrap_pack_items"

    id = db.Column(db.Integer, primary_key=True)
    pack_id = db.Column(db.Integer, db.ForeignKey("scrap_packs.id"), nullable=False)
    pack = db.relationship("ScrapPack", foreign_keys=[pack_id], backref="items")
    batch_id = db.Column(db.Integer, db.ForeignKey("fg_batches.id"), nullable=False)
    batch = db.relationship("FGBatch", foreign_keys=[batch_id])


class Quotation(CreatedAtMixin, db.Model):
    # Sales S1: customer ko bheji jaane wali quotation. Aage chalkar (Finalize) yahi document "Order" ban jaata hai aur Production order banata hai.
    # Revision (rate badalna) isi number ke andar rahegi (revision_no) — alag number nahi. Customer Master se juda hai; lines me product + rate.
    __tablename__ = "quotations"

    id = db.Column(db.Integer, primary_key=True)
    quote_no = db.Column(db.String(20), unique=True, nullable=False)          # QT-2026-001

    customer_id = db.Column(db.Integer, db.ForeignKey("customers.id"), nullable=False)
    customer = db.relationship("Customer", foreign_keys=[customer_id])

    quote_date = db.Column(db.Date, nullable=False)
    valid_until = db.Column(db.Date, nullable=True)                           # is date ke baad quotation ka rate valid nahi
    needed_by_date = db.Column(db.Date, nullable=True)                        # customer ko maal kab tak chahiye (Finalize par production order me jaayegi)

    payment_terms_id = db.Column(db.Integer, db.ForeignKey("payment_terms.id"), nullable=True)
    payment_terms = db.relationship("PaymentTerm", foreign_keys=[payment_terms_id])
    delivery_terms = db.Column(db.String(255), nullable=True)                 # jaise "Ex-works, 15 days after PO"
    terms = db.Column(db.String(500), nullable=True)                          # baaki shartein (packing, TC, quality)
    notes = db.Column(db.String(255), nullable=True)                          # andar ke liye note (customer ko print me nahi)

    # Draft -> Sent -> Approved / Rejected ; Draft -> Cancelled. Approved -> Finalize -> Ordered (production orders ban jaate hain).
    status = db.Column(db.String(20), default="Draft", nullable=False)
    # Finalize (S2): customer ka PO number / date / copy, kab finalize hua, aur kai products ho to production orders ka bundle number
    customer_po_no = db.Column(db.String(50), nullable=True)
    customer_po_date = db.Column(db.Date, nullable=True)
    po_file = db.Column(db.String(255), nullable=True)                        # uploads ke andar relative path, hamesha "/" se joda hua
    finalized_at = db.Column(db.DateTime, nullable=True)
    # W1 "kisne kiya" (U2): login user se apne aap bharta hai; purane rows me NULL (list me "—")
    created_by_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=True)
    created_by = db.relationship("User", foreign_keys="Quotation.created_by_id")
    status_by_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=True)
    status_by = db.relationship("User", foreign_keys="Quotation.status_by_id")
    finalized_by_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=True)
    finalized_by = db.relationship("User", foreign_keys="Quotation.finalized_by_id")
    bundle_no = db.Column(db.String(20), nullable=True)
    revision_no = db.Column(db.Integer, default=0, nullable=False)
    is_deleted = db.Column(db.Boolean, default=False, nullable=False)
    # Point 9 (client meeting 3): koi line aaj ki cost se kam rate par ho to status "Waiting approval" (Sent / Print / Approve / Finalize band) jab tak
    # Owner (Admin / Developer) approve na kare. Approve par status Draft ho jaata hai aur ye teen fields bhar jaati hain (wajah zaroori).
    loss_note = db.Column(db.String(255), nullable=True)
    loss_approved_by_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=True)
    loss_approved_by = db.relationship("User", foreign_keys="Quotation.loss_approved_by_id")
    loss_approved_at = db.Column(db.DateTime, nullable=True)

    @property
    def is_inter_state(self):
        # Customer ka state aur apni (pehli active) branch ka state alag ho to IGST, warna CGST + SGST
        branch = Branch.query.filter_by(is_deleted=False, is_active=True).order_by(Branch.id).first()
        customer_state = self.customer.state if self.customer else None
        branch_state = branch.state if branch else None
        if customer_state and branch_state and customer_state.id == branch_state.id:
            return False
        return True

    @property
    def summary(self):
        # Quotation ka hisaab ek jagah (list, view, print). Order: line ka discount PEHLE, phir charges (Add / Minus, Charges Master se),
        # phir GST items + charges ke total par (app/tax.py, PO jaisa hi rule).
        tax_lines = [(line.net_value, line.tax_rate.rate_percent if line.tax_rate else 0) for line in self.lines]
        net = 0
        for row in self.charge_rows:
            net += -row["amount"] if row["effect"] == "minus" else row["amount"]
        result = calc_tax(tax_lines, round(net, 2))
        result["cgst"], result["sgst"] = split_tax(result["tax_total"])
        result["inter"] = self.is_inter_state
        result["discount_total"] = round(sum(line.discount_amount for line in self.lines), 2)
        result["gross_total"] = round(sum(line.gross_value for line in self.lines), 2)
        result["charge_rows"] = self.charge_rows
        return result

    @property
    def charge_rows(self):
        # Charges ki list (naam, amount, add / minus) — display aur hisaab dono yahin se
        return [{"name": row.charge.name if row.charge else "Charge", "amount": row.amount, "effect": row.effect} for row in self.charge_lines]


class QuotationLine(CreatedAtMixin, db.Model):
    __tablename__ = "quotation_lines"

    id = db.Column(db.Integer, primary_key=True)
    quotation_id = db.Column(db.Integer, db.ForeignKey("quotations.id"), nullable=False)
    quotation = db.relationship("Quotation", foreign_keys=[quotation_id], backref=db.backref("lines", order_by="QuotationLine.id"))

    product_id = db.Column(db.Integer, db.ForeignKey("products.id"), nullable=False)
    product = db.relationship("Product", foreign_keys=[product_id])

    qty = db.Column(db.Float, nullable=False)                                 # product ki apni unit me (KG / PCS)
    rate = db.Column(db.Float, nullable=False)                                # per unit, tax se pehle
    discount_percent = db.Column(db.Float, default=0, nullable=False)
    tax_rate_id = db.Column(db.Integer, db.ForeignKey("tax_rates.id"), nullable=True)
    tax_rate = db.relationship("TaxRate", foreign_keys=[tax_rate_id])
    remarks = db.Column(db.String(150), nullable=True)
    # Finalize par is line ka Production order (har product ka apna order). Plant ko party ka naam nahi dikhta, isliye link sirf is taraf se.
    production_order_id = db.Column(db.Integer, db.ForeignKey("production_orders.id"), nullable=True)
    production_order = db.relationship("ProductionOrder", foreign_keys=[production_order_id])

    @property
    def gross_value(self):
        return line_value(self.qty or 0, self.rate or 0)

    @property
    def discount_amount(self):
        return round(self.gross_value * (self.discount_percent or 0) / 100, 2)

    @property
    def net_value(self):
        # Discount ke baad, GST se pehle
        return round(self.gross_value - self.discount_amount, 2)


class QuotationCharge(CreatedAtMixin, db.Model):
    # Quotation ke charges (Shipping, Labour ...) — Charges Master se, PO ke PurchaseOrderCharge jaisa. effect: "add" total me judta hai, "minus" katta hai.
    __tablename__ = "quotation_charges"

    id = db.Column(db.Integer, primary_key=True)
    quotation_id = db.Column(db.Integer, db.ForeignKey("quotations.id"), nullable=False)
    quotation = db.relationship("Quotation", foreign_keys=[quotation_id], backref=db.backref("charge_lines", order_by="QuotationCharge.id"))
    charge_id = db.Column(db.Integer, db.ForeignKey("charges.id"), nullable=False)
    charge = db.relationship("Charge", foreign_keys=[charge_id])
    amount = db.Column(db.Float, nullable=False)
    effect = db.Column(db.String(10), nullable=False)



class QuotationRevision(CreatedAtMixin, db.Model):
    # Sales S1.2: Sent quotation badli gayi to R1, R2 ... — number wahi, purana roop snapshot (JSON) me yahan rehta hai, taaki "500 se 350" jaisi history dikhe.
    # revision_no = naya revision (R1 ban raha ho to 1). snapshot = ISS SE PEHLE ka roop (lines, charges, terms, total). changes = auto likha farak, note = user ki wajah.
    __tablename__ = "quotation_revisions"

    id = db.Column(db.Integer, primary_key=True)
    quotation_id = db.Column(db.Integer, db.ForeignKey("quotations.id"), nullable=False)
    quotation = db.relationship("Quotation", foreign_keys=[quotation_id], backref=db.backref("revisions", order_by="QuotationRevision.id"))
    revision_no = db.Column(db.Integer, nullable=False)
    note = db.Column(db.String(255), nullable=False)
    changes = db.Column(db.Text, nullable=True)
    snapshot = db.Column(db.JSON, nullable=False)
    old_total = db.Column(db.Float, nullable=True)
    new_total = db.Column(db.Float, nullable=True)
    # W1 "kisne kiya" (U2): login user se apne aap bharta hai; purane rows me NULL (list me "—")
    created_by_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=True)
    created_by = db.relationship("User", foreign_keys="QuotationRevision.created_by_id")


class DeliveryChallan(CreatedAtMixin, db.Model):
    # Sales S3: maal customer ko bhejne ka document (Delivery Challan). Ek Ordered quotation par kai challan ho sakte hain (partial dispatch).
    # Stock FG ledger (fg_movements, type DISPATCH) me yahin se ghatta hai; cancel = ulti rows.
    __tablename__ = "delivery_challans"

    id = db.Column(db.Integer, primary_key=True)
    challan_no = db.Column(db.String(20), unique=True, nullable=False)        # DC-2026-001
    quotation_id = db.Column(db.Integer, db.ForeignKey("quotations.id"), nullable=False)
    quotation = db.relationship("Quotation", foreign_keys=[quotation_id], backref=db.backref("challans", order_by="DeliveryChallan.id"))
    challan_date = db.Column(db.Date, nullable=False)
    transporter = db.Column(db.String(100), nullable=True)
    vehicle_no = db.Column(db.String(20), nullable=True)
    notes = db.Column(db.String(255), nullable=True)
    # Point 4: plant me is challan ke liye kitne standard box (20 KG) use hue — packing ab Dispatch par hoti hai; user haath se likhta hai.
    # Box ka stock isi se ghatta hai (app/dispatch/box.py). Khaali / 0 = box nahi gina.
    boxes_used = db.Column(db.Integer, nullable=True)
    # Point 10 (All-in-One documents): Transport Bilty ka LR number aur e-Way Bill number (abhi haath se bharte hain, asli GST API nahi)
    lr_no = db.Column(db.String(40), nullable=True)
    eway_no = db.Column(db.String(20), nullable=True)
    # Kaunsa document kaise jayega: {"challan": ["print", "courier"], "tc": ["mail"], ...} (har baar driver ke saath TC nahi jaati). Sirf yaad-dahani; bhejna haath se.
    doc_plan = db.Column(db.JSON, nullable=True)
    status = db.Column(db.String(12), default="Ready", nullable=False)        # Ready (taiyaar, invoice ka intezaar) / Dispatched / Cancelled
    # Point 10: "Dispatch" button (invoice ke baad) kab aur kisne dabaya; purane challan me khaali (wo banate hi Dispatched the)
    dispatched_at = db.Column(db.DateTime, nullable=True)
    dispatched_by_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=True)
    dispatched_by = db.relationship("User", foreign_keys="DeliveryChallan.dispatched_by_id")
    cancel_reason = db.Column(db.String(255), nullable=True)
    cancelled_at = db.Column(db.DateTime, nullable=True)
    # W1 "kisne kiya" (U2): login user se apne aap bharta hai; purane rows me NULL (list me "—")
    created_by_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=True)
    created_by = db.relationship("User", foreign_keys="DeliveryChallan.created_by_id")
    cancelled_by_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=True)
    cancelled_by = db.relationship("User", foreign_keys="DeliveryChallan.cancelled_by_id")
    # S4: jis Sales Invoice me is challan ka maal bill hua. Khaali = abhi bill nahi bana (invoice cancel hone par wapas khaali)
    invoice_id = db.Column(db.Integer, db.ForeignKey("sales_invoices.id"), nullable=True)
    invoice = db.relationship("SalesInvoice", foreign_keys=[invoice_id], backref=db.backref("challans", order_by="DeliveryChallan.id"))
    is_deleted = db.Column(db.Boolean, default=False, nullable=False)


class DeliveryChallanLine(CreatedAtMixin, db.Model):
    # Challan ki ek row = quotation ki ek line ka ek batch se itna maal. Cost us din ke batch cost par freeze (Invoice ka loss gate isi se).
    __tablename__ = "delivery_challan_lines"

    id = db.Column(db.Integer, primary_key=True)
    challan_id = db.Column(db.Integer, db.ForeignKey("delivery_challans.id"), nullable=False)
    challan = db.relationship("DeliveryChallan", foreign_keys=[challan_id], backref=db.backref("lines", order_by="DeliveryChallanLine.id"))
    quotation_line_id = db.Column(db.Integer, db.ForeignKey("quotation_lines.id"), nullable=False)
    quotation_line = db.relationship("QuotationLine", foreign_keys=[quotation_line_id], backref="challan_lines")
    batch_id = db.Column(db.Integer, db.ForeignKey("fg_batches.id"), nullable=False)
    batch = db.relationship("FGBatch", foreign_keys=[batch_id])
    qty = db.Column(db.Float, nullable=False)
    unit_cost = db.Column(db.Float, default=0, nullable=False)
    from_own_order = db.Column(db.Boolean, default=True, nullable=False)       # False = free (Own) stock se nikala gaya extra
    # fix_list #13: maal kahan se aaya — "own" (is quotation ke order ka), "free" (in-house / extra stock), "borrowed" (kisi doosri quotation ke order ka maal,
    # reason ke saath). Borrowed me donor quotation yaad rehta hai taaki us quotation par "maal kam / udhaar diya" dikha sakein.
    source_kind = db.Column(db.String(10), default="own", nullable=False)
    borrowed_from_quotation_id = db.Column(db.Integer, db.ForeignKey("quotations.id"), nullable=True)
    borrowed_from_quotation = db.relationship("Quotation", foreign_keys=[borrowed_from_quotation_id])
    borrow_reason = db.Column(db.String(255), nullable=True)


class SalesVoucherType(db.Model):
    # Tally ke Sales voucher type (Bill Sales, Cash Sales...). Hisaab sabka ek jaisa; farak sirf naam aur bill number ki series ka.
    # prefix khaali = common "INV" series, warna apni series (PREFIX-saal-001). Delete nahi hota, is_active = False.
    __tablename__ = "sales_voucher_types"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(50), unique=True, nullable=False)
    prefix = db.Column(db.String(6), nullable=True)
    is_active = db.Column(db.Boolean, default=True, nullable=False)


class SalesInvoice(CreatedAtMixin, db.Model):
    # Sales S4: Tax Invoice — dispatch (challan) hue maal ka bill. Quotation ki rate / discount / GST se banta hai (invoice par badal sakte hain).
    # Status: "Posted" (customer ledger me Dr) / "Waiting approval" (rate cost se kam — Owner approve kare tab Posted) / "Cancelled".
    __tablename__ = "sales_invoices"

    id = db.Column(db.Integer, primary_key=True)
    invoice_no = db.Column(db.String(20), unique=True, nullable=False)         # INV-2026-001
    quotation_id = db.Column(db.Integer, db.ForeignKey("quotations.id"), nullable=False)
    quotation = db.relationship("Quotation", foreign_keys=[quotation_id], backref=db.backref("invoices", order_by="SalesInvoice.id"))
    invoice_date = db.Column(db.Date, nullable=False)
    # Paisa kab tak aana chahiye (invoice date + payment terms ke credit days). Bill banate waqt freeze; purane invoices me khaali = invoice date
    due_date = db.Column(db.Date, nullable=True)
    tax_type = db.Column(db.String(10), nullable=False)                        # "intra" = CGST + SGST, "inter" = IGST (bill ke din ki copy)
    status = db.Column(db.String(20), default="Posted", nullable=False)
    remarks = db.Column(db.String(255), nullable=True)
    irn = db.Column(db.String(64), nullable=True)                              # Point 10: e-Invoice IRN (haath se bharte hain, asli GST API nahi)
    # 6.5: sarkari e-Invoice portal se mili baaki detail (haath se). signed_qr = portal ka "Signed QR Code" text; bill par isi ka QR banta hai
    ack_no = db.Column(db.String(20), nullable=True)
    ack_date = db.Column(db.Date, nullable=True)
    signed_qr = db.Column(db.Text, nullable=True)
    # Tally Sales voucher ke do popup, bill ke din ki copy (ERP screen se bane bill me khaali):
    dispatch_details = db.Column(db.JSON, nullable=True)                       # gaadi, LR no., kis se bheja, kahan
    party_details = db.Column(db.JSON, nullable=True)                          # "Bill to" jaisa chhapna hai + us din ka GSTIN / state
    sales_type_id = db.Column(db.Integer, db.ForeignKey("sales_voucher_types.id", name="fk_sales_invoices_sales_type_id"), nullable=True)   # ERP se bane bill me khaali
    sales_type = db.relationship("SalesVoucherType", foreign_keys=[sales_type_id])

    # Totals bill banate waqt server nikaal ke rakhta hai (rupee, 2 decimal)
    subtotal = db.Column(db.Float, default=0, nullable=False)                  # discount ke baad, tax aur charges se pehle
    charges_total = db.Column(db.Float, default=0, nullable=False)             # Add (+) aur Minus (-) ka jod
    tax_total = db.Column(db.Float, default=0, nullable=False)
    total_amount = db.Column(db.Float, default=0, nullable=False)              # customer se lena baaki

    # Loss gate: cost_total = dispatch ke din ki batch cost ka jod. has_loss = koi line cost se kam rate par. loss_amount = us line-wise kami ka jod.
    cost_total = db.Column(db.Float, default=0, nullable=False)
    has_loss = db.Column(db.Boolean, default=False, nullable=False)
    loss_amount = db.Column(db.Float, default=0, nullable=False)
    loss_note = db.Column(db.String(255), nullable=True)                       # Owner ne approve karte waqt jo wajah likhi
    loss_approved_at = db.Column(db.DateTime, nullable=True)

    cancel_reason = db.Column(db.String(255), nullable=True)
    cancelled_at = db.Column(db.DateTime, nullable=True)
    # W1 "kisne kiya" (U2): login user se apne aap bharta hai; purane rows me NULL (list me "—")
    created_by_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=True)
    created_by = db.relationship("User", foreign_keys="SalesInvoice.created_by_id")
    loss_approved_by_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=True)
    loss_approved_by = db.relationship("User", foreign_keys="SalesInvoice.loss_approved_by_id")
    cancelled_by_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=True)
    cancelled_by = db.relationship("User", foreign_keys="SalesInvoice.cancelled_by_id")
    is_deleted = db.Column(db.Boolean, default=False, nullable=False)

    @property
    def is_inter_state(self):
        return self.tax_type == "inter"

    @property
    def due_on(self):
        return self.due_date or self.invoice_date

    def days_overdue(self, as_on):
        # as_on tak kitne din late (0 ya kam = abhi due nahi)
        return (as_on - self.due_on).days

    @property
    def paid(self):
        # Is invoice ke against mila paisa (Cancelled receipt ki allocation nahi ginte)
        old = sum(a.amount for a in self.allocations if a.receipt and a.receipt.status == "Posted")
        return round(old + posted_ref_total(self.bill_refs), 2)        # + Tally Receipt voucher ke bill-wise refs

    @property
    def credited(self):
        # S7: is invoice ke against Posted Credit Notes (Sales Return) ka jod. Cancelled return nahi ginte
        return round(sum(r.total_amount for r in self.returns if r.status == "Posted" and not r.is_deleted), 2)

    @property
    def goods_dispatched(self):
        # Invoice ab maal se pehle banta hai: return tabhi jab kam se kam ek challan sach me Dispatched ho chuka ho
        return any(c.status == "Dispatched" and not c.is_deleted for c in self.challans)

    @property
    def returnable_total(self):
        # S7: is invoice ka kitna maal abhi wapas aa sakta hai (qty ka jod). 0 = sab wapas aa chuka (ya maal abhi gaya hi nahi)
        if not self.goods_dispatched:
            return 0.0
        total = 0.0
        for line in self.lines:
            back = sum(r.qty for r in line.return_lines if r.sales_return.status == "Posted" and not r.sales_return.is_deleted)
            total += max(line.qty - back, 0)
        return round(total, 4)

    @property
    def outstanding(self):
        # Customer se abhi lena baaki = total - mila paisa - credit note. Posted nahi (Waiting / Cancelled) invoice par kuch lena nahi.
        # Credit note baaki se zyada ho (invoice pehle hi paid tha) to baaki 0 — wo extra customer ledger me credit ban kar rehta hai
        if self.status != "Posted":
            return 0.0
        return max(round(self.total_amount - self.paid - self.credited, 2), 0.0)

    @property
    def payment_state(self):
        # "Paid" / "Credited" (sirf credit note se nipta) / "Part paid" / "Unpaid" (sirf Posted invoice ke liye)
        if self.status != "Posted":
            return None
        if self.outstanding <= 0.004:
            return "Credited" if self.paid <= 0.004 and self.credited > 0.004 else "Paid"
        return "Part paid" if self.paid > 0.004 else "Unpaid"

    @property
    def charge_rows(self):
        return [{"name": row.charge.name if row.charge else "Charge", "amount": row.amount, "effect": row.effect} for row in self.charge_lines]

    @property
    def summary(self):
        # Quotation.summary jaisa hi hisaab: line discount pehle, phir charges, phir GST (app/tax.py)
        tax_lines = [(line.net_value, line.tax_rate.rate_percent if line.tax_rate else 0) for line in self.lines]
        net = 0
        for row in self.charge_rows:
            net += -row["amount"] if row["effect"] == "minus" else row["amount"]
        result = calc_tax(tax_lines, round(net, 2))
        result["cgst"], result["sgst"] = split_tax(result["tax_total"])
        result["inter"] = self.is_inter_state
        result["discount_total"] = round(sum(line.discount_amount for line in self.lines), 2)
        result["gross_total"] = round(sum(line.gross_value for line in self.lines), 2)
        result["charge_rows"] = self.charge_rows
        return result


class SalesInvoiceLine(CreatedAtMixin, db.Model):
    # Invoice ki ek row = quotation ki ek line ka itna dispatched maal. qty challans ke jod se aati hai; unit_cost challan ki cost ka weighted average.
    __tablename__ = "sales_invoice_lines"

    id = db.Column(db.Integer, primary_key=True)
    invoice_id = db.Column(db.Integer, db.ForeignKey("sales_invoices.id"), nullable=False)
    invoice = db.relationship("SalesInvoice", foreign_keys=[invoice_id], backref=db.backref("lines", order_by="SalesInvoiceLine.id"))
    quotation_line_id = db.Column(db.Integer, db.ForeignKey("quotation_lines.id"), nullable=False)
    quotation_line = db.relationship("QuotationLine", foreign_keys=[quotation_line_id])
    qty = db.Column(db.Float, nullable=False)
    rate = db.Column(db.Float, nullable=False)                                 # per unit, discount aur tax se pehle
    discount_percent = db.Column(db.Float, default=0, nullable=False)
    tax_rate_id = db.Column(db.Integer, db.ForeignKey("tax_rates.id"), nullable=True)
    tax_rate = db.relationship("TaxRate", foreign_keys=[tax_rate_id])
    unit_cost = db.Column(db.Float, default=0, nullable=False)                 # per unit asli cost (loss gate isi se)

    @property
    def product(self):
        return self.quotation_line.product

    @property
    def gross_value(self):
        return line_value(self.qty or 0, self.rate or 0)

    @property
    def discount_amount(self):
        return round(self.gross_value * (self.discount_percent or 0) / 100, 2)

    @property
    def net_value(self):
        return round(self.gross_value - self.discount_amount, 2)

    @property
    def net_unit_price(self):
        # Discount ke baad per unit bikri bhaav (loss gate cost se isi ko milata hai)
        return round((self.rate or 0) * (1 - (self.discount_percent or 0) / 100), 4)

    @property
    def loss_per_unit(self):
        # Cost bhaav se upar ho to kami (rupee, paise tak round), warna 0
        gap = round(self.unit_cost or 0, 2) - round(self.net_unit_price, 2)
        return round(gap, 2) if gap > 0 else 0

    @property
    def loss_value(self):
        return round(self.loss_per_unit * (self.qty or 0), 2)


class SalesInvoiceCharge(CreatedAtMixin, db.Model):
    # Invoice ke charges (Shipping, Labour ...) — Charges Master se. Pehle invoice par quotation ke charges aate hain, baad ke invoices par nahi.
    __tablename__ = "sales_invoice_charges"

    id = db.Column(db.Integer, primary_key=True)
    invoice_id = db.Column(db.Integer, db.ForeignKey("sales_invoices.id"), nullable=False)
    invoice = db.relationship("SalesInvoice", foreign_keys=[invoice_id], backref=db.backref("charge_lines", order_by="SalesInvoiceCharge.id"))
    charge_id = db.Column(db.Integer, db.ForeignKey("charges.id"), nullable=False)
    charge = db.relationship("Charge", foreign_keys=[charge_id])
    amount = db.Column(db.Float, nullable=False)
    effect = db.Column(db.String(10), nullable=False)


class PaymentMode(CreatedAtMixin, db.Model):
    # Payment Modes master (Cash, Bank transfer, UPI, Cheque ...) — Receipt form ke "Payment mode" dropdown ki source (hardcoded list nahi).
    __tablename__ = "payment_modes"

    id = db.Column(db.Integer, primary_key=True)
    code = db.Column(db.String(20), unique=True, nullable=False)              # auto serial PM-0001
    name = db.Column(db.String(100), nullable=False)
    is_active = db.Column(db.Boolean, default=True, nullable=False)
    is_deleted = db.Column(db.Boolean, default=False, nullable=False)
    # Accounts A3: is mode ka paisa kis ledger me jaata hai (Cash-in-hand / Bank Accounts). Pehli receipt par apne aap ban jaata hai (accounts/autopost.py)
    ledger_id = db.Column(db.Integer, db.ForeignKey("ledgers.id", name="fk_payment_modes_ledger"), nullable=True)
    ledger = db.relationship("Ledger", foreign_keys=[ledger_id])


class SalesReceipt(CreatedAtMixin, db.Model):
    # Sales S5: customer se mila paisa (Receipt). Customer ledger me Cr (balance plus = lena kam). Kuch invoices ke against (allocations),
    # jo bacha wo "On account" (advance) — baad me kisi invoice se jod sakte hain. Cancel = ledger wapas, allocations khatam.
    __tablename__ = "sales_receipts"

    id = db.Column(db.Integer, primary_key=True)
    receipt_no = db.Column(db.String(20), unique=True, nullable=False)        # RC-2026-001
    customer_id = db.Column(db.Integer, db.ForeignKey("customers.id"), nullable=False)
    customer = db.relationship("Customer", foreign_keys=[customer_id])
    receipt_date = db.Column(db.Date, nullable=False)
    amount = db.Column(db.Float, nullable=False)
    payment_mode_id = db.Column(db.Integer, db.ForeignKey("payment_modes.id"), nullable=False)
    payment_mode = db.relationship("PaymentMode", foreign_keys=[payment_mode_id])
    reference = db.Column(db.String(60), nullable=True)                        # UTR / cheque number / UPI ref
    notes = db.Column(db.String(255), nullable=True)
    status = db.Column(db.String(12), default="Posted", nullable=False)       # Posted / Cancelled
    cancel_reason = db.Column(db.String(255), nullable=True)
    cancelled_at = db.Column(db.DateTime, nullable=True)
    # W1 "kisne kiya" (U2): login user se apne aap bharta hai; purane rows me NULL (list me "—")
    created_by_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=True)
    created_by = db.relationship("User", foreign_keys="SalesReceipt.created_by_id")
    cancelled_by_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=True)
    cancelled_by = db.relationship("User", foreign_keys="SalesReceipt.cancelled_by_id")
    is_deleted = db.Column(db.Boolean, default=False, nullable=False)

    @property
    def allocated(self):
        return round(sum(a.amount for a in self.allocations), 2)

    @property
    def on_account(self):
        # Receipt ka wo hissa jo kisi invoice se nahi juda (advance / on account)
        return round(self.amount - self.allocated, 2)


class SalesReceiptAllocation(CreatedAtMixin, db.Model):
    # Receipt ka itna paisa is invoice ke against laga (bill-by-bill "Against Ref")
    __tablename__ = "sales_receipt_allocations"

    id = db.Column(db.Integer, primary_key=True)
    receipt_id = db.Column(db.Integer, db.ForeignKey("sales_receipts.id"), nullable=False)
    receipt = db.relationship("SalesReceipt", foreign_keys=[receipt_id], backref=db.backref("allocations", order_by="SalesReceiptAllocation.id"))
    invoice_id = db.Column(db.Integer, db.ForeignKey("sales_invoices.id"), nullable=False)
    invoice = db.relationship("SalesInvoice", foreign_keys=[invoice_id], backref=db.backref("allocations", order_by="SalesReceiptAllocation.id"))
    amount = db.Column(db.Float, nullable=False)


class SalesReturn(CreatedAtMixin, db.Model):
    # Sales S7: Sales Return / Credit Note — Posted invoice ka maal customer ne wapas bheja. Customer ledger me Cr (lena kam), invoice ka baaki kam.
    # Achha maal usi batch me wapas FG stock me (fg_movements, type SALES_RETURN); kharab maal stock me nahi aata (sirf credit milta hai).
    # Cancel = ledger wapas + stock ki ulti rows.
    __tablename__ = "sales_returns"

    id = db.Column(db.Integer, primary_key=True)
    return_no = db.Column(db.String(20), unique=True, nullable=False)          # CN-2026-001
    invoice_id = db.Column(db.Integer, db.ForeignKey("sales_invoices.id"), nullable=False)
    invoice = db.relationship("SalesInvoice", foreign_keys=[invoice_id], backref=db.backref("returns", order_by="SalesReturn.id"))
    return_date = db.Column(db.Date, nullable=False)
    reason = db.Column(db.String(255), nullable=False)
    status = db.Column(db.String(12), default="Posted", nullable=False)         # Posted / Cancelled
    subtotal = db.Column(db.Float, default=0, nullable=False)                   # discount ke baad, tax se pehle
    tax_total = db.Column(db.Float, default=0, nullable=False)
    total_amount = db.Column(db.Float, default=0, nullable=False)               # customer ko itna credit
    cancel_reason = db.Column(db.String(255), nullable=True)
    cancelled_at = db.Column(db.DateTime, nullable=True)
    # W1 "kisne kiya" (U2): login user se apne aap bharta hai; purane rows me NULL (list me "—")
    created_by_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=True)
    created_by = db.relationship("User", foreign_keys="SalesReturn.created_by_id")
    cancelled_by_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=True)
    cancelled_by = db.relationship("User", foreign_keys="SalesReturn.cancelled_by_id")
    is_deleted = db.Column(db.Boolean, default=False, nullable=False)

    @property
    def customer(self):
        return self.invoice.quotation.customer

    @property
    def groups(self):
        # Invoice line ke hisaab se jod (ek line ka maal kai batch se aaya ho to kai rows) — credit isi se nikalta hai
        order, rows = [], {}
        for row in self.lines:
            if row.invoice_line_id not in rows:
                rows[row.invoice_line_id] = {"invoice_line": row.invoice_line, "qty": 0.0, "good_qty": 0.0}
                order.append(row.invoice_line_id)
            rows[row.invoice_line_id]["qty"] += row.qty
            rows[row.invoice_line_id]["good_qty"] += row.good_qty
        out = []
        for key in order:
            g = rows[key]
            line = g["invoice_line"]
            gross = line_value(round(g["qty"], 4), line.rate or 0)
            disc = round(gross * (line.discount_percent or 0) / 100, 2)
            g.update({"qty": round(g["qty"], 4), "good_qty": round(g["good_qty"], 4), "damaged_qty": round(g["qty"] - g["good_qty"], 4),
                      "gross": gross, "discount": disc, "net": round(gross - disc, 2)})
            out.append(g)
        return out

    @property
    def summary(self):
        tax_lines = [(g["net"], g["invoice_line"].tax_rate.rate_percent if g["invoice_line"].tax_rate else 0) for g in self.groups]
        result = calc_tax(tax_lines, 0)
        result["cgst"], result["sgst"] = split_tax(result["tax_total"])
        result["inter"] = self.invoice.is_inter_state
        result["discount_total"] = round(sum(g["discount"] for g in self.groups), 2)
        result["gross_total"] = round(sum(g["gross"] for g in self.groups), 2)
        return result


class SalesReturnLine(CreatedAtMixin, db.Model):
    # Return ki ek row = invoice line ka itna maal, ek challan row (ek batch) se wapas. good_qty = stock me wapas gaya, baaki kharab (stock me nahi).
    __tablename__ = "sales_return_lines"

    id = db.Column(db.Integer, primary_key=True)
    return_id = db.Column(db.Integer, db.ForeignKey("sales_returns.id"), nullable=False)
    sales_return = db.relationship("SalesReturn", foreign_keys=[return_id], backref=db.backref("lines", order_by="SalesReturnLine.id"))
    invoice_line_id = db.Column(db.Integer, db.ForeignKey("sales_invoice_lines.id"), nullable=False)
    invoice_line = db.relationship("SalesInvoiceLine", foreign_keys=[invoice_line_id], backref="return_lines")
    challan_line_id = db.Column(db.Integer, db.ForeignKey("delivery_challan_lines.id"), nullable=False)
    challan_line = db.relationship("DeliveryChallanLine", foreign_keys=[challan_line_id], backref="return_lines")
    batch_id = db.Column(db.Integer, db.ForeignKey("fg_batches.id"), nullable=False)
    batch = db.relationship("FGBatch", foreign_keys=[batch_id])
    qty = db.Column(db.Float, nullable=False)
    good_qty = db.Column(db.Float, default=0, nullable=False)


class ReturnRequest(CreatedAtMixin, db.Model):
    # Store ki "return request": itna maal wapas hona hai, accountant note banaye. Isse stock / paisa KUCH nahi badalta —
    # badlav tab hota hai jab accountant Tally me Credit note (sales) / Debit note (purchase) banata hai. Logic: app/return_requests/service.py
    __tablename__ = "return_requests"

    id = db.Column(db.Integer, primary_key=True)
    request_no = db.Column(db.String(20), unique=True, nullable=False)          # RR-2026-001
    kind = db.Column(db.String(10), nullable=False)                             # "sales" = customer ne wapas bheja, "purchase" = vendor ko wapas bhejna
    sales_invoice_id = db.Column(db.Integer, db.ForeignKey("sales_invoices.id"), nullable=True)
    sales_invoice = db.relationship("SalesInvoice", foreign_keys=[sales_invoice_id])
    purchase_invoice_id = db.Column(db.Integer, db.ForeignKey("purchase_invoices.id"), nullable=True)
    purchase_invoice = db.relationship("PurchaseInvoice", foreign_keys=[purchase_invoice_id])
    request_date = db.Column(db.Date, nullable=False)
    reason = db.Column(db.String(255), nullable=False)
    status = db.Column(db.String(12), default="Pending", nullable=False)        # Pending / Done / Rejected / Cancelled (screen par `state` dikhate hain)
    # Accountant ne jo note banaya (Done hone par bharta hai)
    sales_return_id = db.Column(db.Integer, db.ForeignKey("sales_returns.id"), nullable=True)
    sales_return = db.relationship("SalesReturn", foreign_keys=[sales_return_id])
    purchase_return_id = db.Column(db.Integer, db.ForeignKey("purchase_returns.id"), nullable=True)
    purchase_return = db.relationship("PurchaseReturn", foreign_keys=[purchase_return_id])
    # Reject (accountant) ya Cancel (store) ki wajah
    closed_note = db.Column(db.String(255), nullable=True)
    closed_at = db.Column(db.DateTime, nullable=True)
    closed_by_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=True)
    closed_by = db.relationship("User", foreign_keys="ReturnRequest.closed_by_id")
    created_by_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=True)
    created_by = db.relationship("User", foreign_keys="ReturnRequest.created_by_id")
    is_deleted = db.Column(db.Boolean, default=False, nullable=False)

    @property
    def note(self):
        return self.sales_return if self.kind == "sales" else self.purchase_return

    @property
    def state(self):
        # Accountant ne note banakar baad me cancel kar diya to request dobara "Pending" (kaam abhi baaki hai)
        if self.status == "Done" and (self.note is None or self.note.status == "Cancelled"):
            return "Pending"
        return self.status

    @property
    def note_no(self):
        if self.note is None:
            return ""
        return self.note.return_no if self.kind == "sales" else self.note.pr_no

    @property
    def bill_no(self):
        return self.sales_invoice.invoice_no if self.kind == "sales" else self.purchase_invoice.pi_no

    @property
    def party_name(self):
        return self.sales_invoice.quotation.customer.name if self.kind == "sales" else self.purchase_invoice.vendor.name


class ReturnRequestLine(CreatedAtMixin, db.Model):
    # Request ki ek row = invoice / bill ki ek line se kitna wapas
    __tablename__ = "return_request_lines"

    id = db.Column(db.Integer, primary_key=True)
    request_id = db.Column(db.Integer, db.ForeignKey("return_requests.id"), nullable=False)
    request = db.relationship("ReturnRequest", foreign_keys=[request_id], backref=db.backref("lines", order_by="ReturnRequestLine.id"))
    sales_invoice_line_id = db.Column(db.Integer, db.ForeignKey("sales_invoice_lines.id"), nullable=True)
    sales_invoice_line = db.relationship("SalesInvoiceLine", foreign_keys=[sales_invoice_line_id])
    purchase_invoice_line_id = db.Column(db.Integer, db.ForeignKey("purchase_invoice_lines.id"), nullable=True)
    purchase_invoice_line = db.relationship("PurchaseInvoiceLine", foreign_keys=[purchase_invoice_line_id])
    qty = db.Column(db.Float, default=0, nullable=False)              # sales: kul wapas aaya maal; purchase: passed maal me se
    damaged_qty = db.Column(db.Float, default=0, nullable=False)      # sirf sales: qty me se kitna kharab
    rejected_qty = db.Column(db.Float, default=0, nullable=False)     # sirf purchase: QC me reject hue maal me se

    @property
    def item_name(self):
        if self.sales_invoice_line is not None:
            return self.sales_invoice_line.product.name
        material = self.purchase_invoice_line.raw_material
        return material.name if material else "Material"

    @property
    def unit_code(self):
        if self.sales_invoice_line is not None:
            unit = self.sales_invoice_line.product.base_unit
        else:
            unit = self.purchase_invoice_line.unit
        return unit.code if unit else ""


# ======================= Phase 0: Login + Roles / Permissions =======================
# Ab user ka koi "type" nahi — sirf Role (23 Nov user ka faisla). Developer aur Admin bhi ordinary roles hain (Role.system_key), baaki Admin ke banaye roles.
# Login ID = mobile number (user ka faisla 23 Nov) — 10 digit, unique. Hard delete nahi: is_active se band karte hain.
class User(UserMixin, CreatedAtMixin, db.Model):   # UserMixin = Flask-Login ke liye (get_id, is_authenticated)
    __tablename__ = "users"

    id = db.Column(db.Integer, primary_key=True)
    code = db.Column(db.String(20), unique=True, nullable=True)
    full_name = db.Column(db.String(100), nullable=False)
    mobile = db.Column(db.String(15), unique=True, nullable=False)       # normalize hoke (sirf 10 digit); inactive users ka bhi unique rehta hai
    password_hash = db.Column(db.String(255), nullable=False)
    role_id = db.Column(db.Integer, db.ForeignKey("roles.id"), nullable=False)   # har user ka ek role (Developer / Admin bhi role hi hain)
    role = db.relationship("Role", foreign_keys=[role_id], backref="users")
    is_active = db.Column(db.Boolean, default=True, nullable=False)
    must_change_password = db.Column(db.Boolean, default=True, nullable=False)   # naya user / Admin reset ke baad pehle login par password badalna zaroori
    # session_version: Admin user ko deactivate / reset kare to +1 (role badalne par nahi — rights live reload hote hain) — uske purane khule session agli request par band
    session_version = db.Column(db.Integer, default=1, nullable=False)
    last_login_at = db.Column(db.DateTime, nullable=True)
    created_by_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=True)
    # 8.1: aakhri din jab tak login chalega (CA jaise bahar ke log ke liye). NULL = koi seema nahi. Is din ke baad login band, khula session bhi
    access_until = db.Column(db.Date, nullable=True)

    def access_ended(self, today=None):
        if self.access_until is None:
            return False
        if today is None:
            from app.production_orders.scheduler import today_ist
            today = today_ist()
        return today > self.access_until

    @property
    def kind(self):
        # Sirf padhne ke liye, column nahi: role.system_key se "developer" / "admin", warna "staff" (= koi custom role).
        # Rights ka asli faisla yahi system role karta hai — alag se koi account type store nahi hota.
        key = self.role.system_key if self.role is not None else None
        return key or "staff"


# Role = pages ki list + har page par level. Roles DB me hote hain (hardcoded nahi). Developer + Admin do built-in (system) roles hain; baaki Admin banata hai.
class Role(CreatedAtMixin, db.Model):
    __tablename__ = "roles"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(60), unique=True, nullable=False)
    description = db.Column(db.String(200), nullable=True)
    is_starter = db.Column(db.Boolean, default=False, nullable=False)
    is_active = db.Column(db.Boolean, default=True, nullable=False)
    # system_key: "developer" / "admin" = built-in role (naam / rights UI se nahi badalte, deactivate nahi hota); NULL = custom role
    system_key = db.Column(db.String(20), unique=True, nullable=True)


# Role ki ek row = ek page key + level (1 = View, 2 = Edit). Row nahi = No access. Special permission (jaise stock_adjustments.approve) bhi yahin, level 2.
class RolePermission(db.Model):
    __tablename__ = "role_permissions"
    __table_args__ = (
        db.UniqueConstraint("role_id", "page_key", name="uq_role_permissions_role_page"),
        db.CheckConstraint("level IN (1, 2)", name="ck_role_permissions_level"),
    )

    id = db.Column(db.Integer, primary_key=True)
    role_id = db.Column(db.Integer, db.ForeignKey("roles.id"), nullable=False)
    role = db.relationship("Role", foreign_keys=[role_id], backref=db.backref("permissions", cascade="all, delete-orphan"))
    page_key = db.Column(db.String(60), nullable=False)
    level = db.Column(db.Integer, nullable=False)


# Admin ceiling: Developer tay karta hai ki Admin kaun se pages / levels use kar sakta aur dusron ko de sakta hai.
# Alag table me, taaki normal Role-edit route se ye kabhi dikhe / badle nahi (security).
class AdminCeiling(db.Model):
    __tablename__ = "admin_ceiling"
    __table_args__ = (db.CheckConstraint("level IN (1, 2)", name="ck_admin_ceiling_level"),)

    id = db.Column(db.Integer, primary_key=True)
    page_key = db.Column(db.String(60), unique=True, nullable=False)
    level = db.Column(db.Integer, nullable=False)


# Audit log: login / logout / failed login, aur user / role / permission ke badlav. Kisne, kab, kya.
# Poora mobile number yahan nahi likhte (privacy) — actor_label me naam + aakhri 4 digit.
class AuditLog(db.Model):
    __tablename__ = "audit_log"

    id = db.Column(db.Integer, primary_key=True)
    at = db.Column(db.DateTime, default=utc_now, nullable=False, index=True)
    actor_user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=True)
    actor_label = db.Column(db.String(100), nullable=True)
    action = db.Column(db.String(40), nullable=False, index=True)       # jaise login_ok, login_failed, user_created, role_permissions_changed
    target_type = db.Column(db.String(30), nullable=True)
    target_id = db.Column(db.Integer, nullable=True)
    detail = db.Column(db.Text, nullable=True)
    ip = db.Column(db.String(45), nullable=True)
    user_agent = db.Column(db.String(200), nullable=True)


# Login lockout ka counter: (mobile ka hash, IP) ke hisaab se galat password ginti — DB me, taaki 2 workers mil ke ginein.
# Mobile ka seedha number yahan nahi rakhte (privacy + unknown numbers ke liye bhi row banti hai) — secret-key se bana hash rakhte hain.
class LoginAttempt(db.Model):
    __tablename__ = "login_attempts"
    __table_args__ = (db.UniqueConstraint("mobile_hash", "ip", name="uq_login_attempts_mobile_ip"),)

    id = db.Column(db.Integer, primary_key=True)
    mobile_hash = db.Column(db.String(64), nullable=False)
    ip = db.Column(db.String(45), nullable=False)
    failed_count = db.Column(db.Integer, default=0, nullable=False)
    locked_until = db.Column(db.DateTime, nullable=True)
    last_failed_at = db.Column(db.DateTime, nullable=True)


class VendorPayment(CreatedAtMixin, db.Model):
    # Accounts A5: vendor ko diya hua paisa (Payment voucher). Vendor ledger me Dr (balance minus = dena kam). Kuch bills ke against (allocations),
    # jo bacha wo "On account" (advance). Cancel = ulta voucher + allocations khatam. Receipt ka mirror.
    __tablename__ = "vendor_payments"

    id = db.Column(db.Integer, primary_key=True)
    payment_no = db.Column(db.String(20), unique=True, nullable=False)        # VP-2026-001
    vendor_id = db.Column(db.Integer, db.ForeignKey("vendors.id"), nullable=False)
    vendor = db.relationship("Vendor", foreign_keys=[vendor_id])
    payment_date = db.Column(db.Date, nullable=False)
    amount = db.Column(db.Float, nullable=False)
    payment_mode_id = db.Column(db.Integer, db.ForeignKey("payment_modes.id"), nullable=False)
    payment_mode = db.relationship("PaymentMode", foreign_keys=[payment_mode_id])
    reference = db.Column(db.String(60), nullable=True)                        # UTR / cheque number
    notes = db.Column(db.String(255), nullable=True)
    status = db.Column(db.String(12), default="Posted", nullable=False)       # Posted / Cancelled
    cancel_reason = db.Column(db.String(255), nullable=True)
    cancelled_at = db.Column(db.DateTime, nullable=True)
    created_by_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=True)
    created_by = db.relationship("User", foreign_keys="VendorPayment.created_by_id")
    cancelled_by_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=True)
    cancelled_by = db.relationship("User", foreign_keys="VendorPayment.cancelled_by_id")
    is_deleted = db.Column(db.Boolean, default=False, nullable=False)

    @property
    def allocated(self):
        return round(sum(a.amount for a in self.allocations), 2)

    @property
    def on_account(self):
        return round(self.amount - self.allocated, 2)


class VendorPaymentAllocation(CreatedAtMixin, db.Model):
    # Payment ka itna paisa is bill ke against laga (bill-by-bill)
    __tablename__ = "vendor_payment_allocations"

    id = db.Column(db.Integer, primary_key=True)
    payment_id = db.Column(db.Integer, db.ForeignKey("vendor_payments.id"), nullable=False)
    payment = db.relationship("VendorPayment", foreign_keys=[payment_id], backref=db.backref("allocations", order_by="VendorPaymentAllocation.id"))
    invoice_id = db.Column(db.Integer, db.ForeignKey("purchase_invoices.id"), nullable=False)
    invoice = db.relationship("PurchaseInvoice", foreign_keys=[invoice_id], backref=db.backref("payment_allocations", order_by="VendorPaymentAllocation.id"))
    amount = db.Column(db.Float, nullable=False)


# ======================= Point 3 (client meeting 3): Review Stock =======================
class ReviewStockItem(CreatedAtMixin, db.Model):
    # QC ke waqt jo maal Review (Hold) me rakha gaya — order-wise track aur 3 raste (Approve OK / Divert smaller spool / Re-cycle Melting).
    __tablename__ = "review_stock_items"

    id = db.Column(db.Integer, primary_key=True)
    review_no = db.Column(db.String(24), unique=True, nullable=False)          # REV-2026-001
    production_output_id = db.Column(db.Integer, db.ForeignKey("production_outputs.id"), nullable=False)
    production_output = db.relationship("ProductionOutput", foreign_keys=[production_output_id], backref="review_items")
    production_order_id = db.Column(db.Integer, db.ForeignKey("production_orders.id"), nullable=False)
    production_order = db.relationship("ProductionOrder", foreign_keys=[production_order_id], backref="review_items")
    product_id = db.Column(db.Integer, db.ForeignKey("products.id"), nullable=False)
    product = db.relationship("Product", foreign_keys=[product_id])
    fg_warehouse_id = db.Column(db.Integer, db.ForeignKey("warehouses.id"), nullable=True)
    fg_warehouse = db.relationship("Warehouse", foreign_keys=[fg_warehouse_id])

    qty = db.Column(db.Float, nullable=False)
    remaining_qty = db.Column(db.Float, nullable=False)
    unit_weight = db.Column(db.Float, default=1, server_default="1", nullable=False)
    status = db.Column(db.String(15), default="Open", server_default="Open", nullable=False)  # Open / Cleared / Cancelled
    note = db.Column(db.String(255), nullable=True)
    created_by_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=True)
    created_by = db.relationship("User", foreign_keys=[created_by_id])

    @property
    def unit_code(self):
        return self.product.base_unit.code if self.product and self.product.base_unit else ""

    @property
    def is_kg_unit(self):
        return self.unit_code.upper() in ("KG", "KGS", "")

    @property
    def remaining_kg(self):
        return round((self.remaining_qty or 0) * (1 if self.is_kg_unit else (self.unit_weight or 1)), 3)

    @property
    def original_kg(self):
        return round((self.qty or 0) * (1 if self.is_kg_unit else (self.unit_weight or 1)), 3)


class ReviewStockAction(CreatedAtMixin, db.Model):
    # Review Stock par liya gaya har faisla: APPROVE (OK -> FG stock), DIVERT (chhote spool -> FG stock), RECYCLE (Melting -> Scrap yard).
    __tablename__ = "review_stock_actions"

    id = db.Column(db.Integer, primary_key=True)
    item_id = db.Column(db.Integer, db.ForeignKey("review_stock_items.id"), nullable=False)
    item = db.relationship("ReviewStockItem", foreign_keys=[item_id], backref=db.backref("actions", order_by="ReviewStockAction.id.desc()"))
    action_type = db.Column(db.String(15), nullable=False)                     # APPROVE / DIVERT / RECYCLE
    qty = db.Column(db.Float, nullable=False)                                  # original item ki unit me ghati qty
    kg = db.Column(db.Float, nullable=False)                                   # KG equivalent
    target_product_id = db.Column(db.Integer, db.ForeignKey("products.id"), nullable=True)
    target_product = db.relationship("Product", foreign_keys=[target_product_id])
    target_qty = db.Column(db.Float, nullable=True)                            # DIVERT par chhote spool ki ginti
    target_batch_no = db.Column(db.String(40), nullable=True)                  # bana hua FG / SCRAP batch no
    note = db.Column(db.String(255), nullable=True)
    acted_by_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=True)
    acted_by = db.relationship("User", foreign_keys=[acted_by_id])
    acted_at = db.Column(db.DateTime, default=utc_now, nullable=False)
