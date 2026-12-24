// The only dictionary of the interface. t('key', {vars}) – {name} is replaced; a value may also be a function of the vars.
// Counting words are [one, many]. Hebrew ranges (6–10) are left to the bidi algorithm on purpose: they read right to left, as in the brochure.
export const DICT = {
  he: {
    dir: 'rtl', langName: 'עברית', otherLang: 'EN', switchLang: 'Switch to English',
    // general
    close: 'סגירה', back: 'חזרה', reset: 'איפוס', undo: 'ביטול הפעולה', m2: 'מ״ר', exit: 'יציאה', sample: 'נתוני דוגמה', sampleTip: 'נתוני הקומה עדיין בהכנה. מוצגת בינתיים תוכנית לדוגמה.',
    illustration: 'ההדמיות והתוכניות להמחשה בלבד.', 
    // boot
    'boot.data': 'טוענים את נתוני הבניין', 'boot.engine': 'מכינים את התצוגה', 'boot.materials': 'חומרים ומרקמים', 'boot.sky': 'שמיים ואור', 'boot.rt': 'השתקפויות', 'boot.building': 'הבניין', 'boot.interiors': 'המשרדים והריהוט', 'boot.site': 'הרחוב והצמחייה', 'boot.far': 'הנוף', 'boot.ui': 'כמעט מוכן',
    'boot.files': '{done} מתוך {total} קבצים', 'boot.mb': '{mb} מ״ב', 'boot.webgl': 'הדפדפן הזה לא מציג תלת־ממד (WebGL2). נסו דפדפן עדכני או מחשב אחר.', 'boot.fail': 'טעינת המודל נכשלה. רעננו את הדף ונסו שוב.',
    // main bar
    views: 'מבטים', walk: 'הליכה', section: 'חתך', photo: 'צילום', share: 'שיתוף', quality: 'איכות', help: 'עזרה', about: 'על המודל', hide: 'הסתרת הממשק', show: 'הצגת הממשק', more: 'עוד', floorsTab: 'קומות', lightTab: 'שעה ואור', menu: 'תפריט ראשי', hiddenHint: 'הממשק מוסתר. להחזרה הקישו H', hiddenTouch: 'הממשק מוסתר. געו בעין כדי להחזיר',
    // floors
    'floors.nav': 'קומות הבניין', L00s: 'קרקע', L11s: 'גג', offices: ['משרד אחד', '{n} משרדים'], areaTotal: '{a} מ״ר משרדים', areaRange: '{a}–{b} מ״ר למשרד', areaEach: '{a} מ״ר', prevFloor: 'קומה אחת למטה', nextFloor: 'קומה אחת למעלה',
    'floor.plan': 'תוכנית {floor}', 'floor.none': 'תוכנית הקומה עדיין לא זמינה.', 'floor.noOffices': 'אין משרדים בקומה הזו.', 'floor.views': 'המבט מהקומה', 'floor.list': 'המשרדים בקומה', grip: 'שינוי גובה החלונית', enlarge: 'הגדלת התוכנית', shrink: 'הקטנת התוכנית',
    road: 'דרך בר יהודה', lobbyEntrance: 'כניסה ללובי הבניין', north: 'צפון', N: 'צ', legend: 'מספר המשרד והשטח במ״ר', legendMod: 'עיצוב שלכם', shotsHere: 'מבטים בקומה הזו',
    'room.lobby': 'לובי', 'room.retail': 'מסחר', 'room.terrace': 'מרפסת', 'room.balcony_shared': 'מרפסת משותפת', 'room.balcony_assigned': 'מרפסת צמודה', 'room.mamad': 'ממ״ק', 'room.utility': 'טכני', 'room.corridor': 'מסדרון', 'room.stairs': 'חדר מדרגות', 'room.wc_m': 'שירותים', 'room.wc_f': 'שירותים', 'room.wc_acc': 'שירותי נכים', 'room.shaft': 'פיר',
    'status.available': 'פנוי', 'status.reserved': 'שמור', 'status.sold': 'נמכר',
    // office
    office: 'משרד {no}', officeArea: 'שטח המשרד', faces: 'פונה ל{list}', and: ' ול', balcony: 'מרפסת צמודה של {a} מ״ר', 'office.views': 'המבט מהמשרד', 'office.lookTo': 'כניסה למשרד ומבט ל{dir}', 'office.fit': 'תכנון פנים', 'office.palette': 'חומרים וגוונים', 'office.applyFloor': 'החלה על כל הקומה', 'office.applied': 'העיצוב הוחל על {n} משרדים ב{floor}', 'office.revert': 'חזרה לתוכנית המקורית', compare: 'השוואה', before: 'לפני', after: 'אחרי', 'office.noViews': 'למשרד הזה עדיין אין נקודת מבט מוגדרת.',
    'sum.desks': 'עמדות עבודה', 'sum.seats': 'מקומות ישיבה', 'sum.rooms': 'חדרים', 'sum.treat': 'חדרי טיפול', 'sum.density': 'מ״ר לעמדה', 'sum.none': 'חלל ריק, מוכן לתכנון שלכם', 'sum.title': 'מה נכנס למשרד', 'sum.wait': 'סופרים את הפריטים…',
    'zone.open': 'עבודה פתוחה', 'zone.private': 'חדרים פרטיים', 'zone.meeting': 'ישיבות', 'zone.lounge': 'לאונג׳', 'zone.kitchen': 'מטבחון', 'zone.reception': 'קבלה', 'zone.clinic': 'טיפול',
    'layout.plan': 'לפי התוכנית', 'layout.open': 'חלל פתוח', 'layout.exec': 'הנהלה', 'layout.clinic': 'מרפאה', 'layout.studio': 'סטודיו', 'layout.shell': 'מעטפת',
    'layoutd.plan': 'המחיצות והריהוט כפי ששורטטו בתוכנית הקומה.', 'layoutd.open': 'שולחנות משותפים, חדר ישיבות ומטבחון.', 'layoutd.exec': 'חדרי מנהלים לאורך החזית וחדר ישיבות גדול.', 'layoutd.clinic': 'חדרי טיפול, קבלה ואזור המתנה.', 'layoutd.studio': 'שולחן גבוה, פינות עבודה ולאונג׳.', 'layoutd.shell': 'בלי מחיצות ובלי ריהוט.',
    'palette.oak': 'אלון', 'palette.graphite': 'גרפיט', 'palette.sand': 'חול', 'palette.olive': 'זית',
    // directions and what is out there (checked against the 360° photographs taken at the height of every floor)
    'dir.n': 'צפון', 'dir.ne': 'צפון־מזרח', 'dir.e': 'מזרח', 'dir.se': 'דרום־מזרח', 'dir.s': 'דרום', 'dir.sw': 'דרום־מערב', 'dir.w': 'מערב', 'dir.nw': 'צפון־מערב',
    'see.sw': 'נשר ורכס הכרמל, מעל דרך בר יהודה', 'see.nw': 'צומת השלום, צ׳ק פוסט ומפרץ חיפה', 'see.n': 'עמק זבולון, הקריות ומפרץ חיפה', 'see.ne': 'פארק האגמים וגבעות הגליל התחתון', 'see.se': 'מורדות הכרמל לכיוון יגור', 'see.s': 'מורדות הכרמל',
    'seen.sw': 'הכרמל', 'seen.nw': 'המפרץ', 'seen.n': 'הקריות', 'seen.ne': 'האגמים', 'seen.se': 'יגור', 'seen.s': 'הכרמל',
    // time
    time: 'שעה', 'time.slider': 'השעה ביום', lights: 'תאורת הבניין', 'lights.auto': 'אוטומטית', 'lights.on': 'דולקת', 'lights.off': 'כבויה', weather: 'מזג אוויר', 'weather.clear': 'בהיר', 'weather.clouds': 'מעונן', 'weather.wet': 'אחרי הגשם', 
    'phase.night': 'לילה', 'phase.dawn': 'שחר', 'phase.morning': 'בוקר', 'phase.noon': 'צהריים', 'phase.afternoon': 'אחר הצהריים', 'phase.golden': 'שעת זהב', 'phase.blue': 'שעה כחולה',
    // views
    'views.street': 'מהרחוב', 'views.air': 'מהאוויר', 'views.inside': 'בתוך הבניין', 'views.tours': 'סיורים מודרכים', 'views.walk': 'הליכה חופשית בבניין', 'views.walkd': 'מתחילים בלובי וממשיכים לכל קומה', 'views.spin': 'סיבוב איטי', 'views.spind': 'כשלא נוגעים, הבניין מסתובב לאט', stops: ['תחנה אחת', '{n} תחנות'], 
    'shot.dusk_corner': 'פינת הבניין בערב', 'shot.sw_facade': 'חזית בר יהודה', 'shot.rear': 'החזית הצפונית', 'shot.entrance': 'רחבת הכניסה', 'shot.cafe': 'בית הקפה', 'shot.roof_terrace': 'מרפסת הגג', 'shot.aerial_roof': 'הגג מלמעלה', 'shot.aerial_dusk': 'מבט ציפור, ערב', 'shot.lobby': 'הלובי', 'shot.elevator_lobby': 'לובי המעליות', 'shot.office_sw': 'משרד מול הכרמל', 'shot.office_ne': 'משרד מול האגמים', 'shot.aerial_day': 'מבט ציפור, יום', 'shot.street_day': 'בר יהודה ביום', 'shot.top': 'מבט על',
    // section
    'section.cut': 'חיתוך', 'section.whole': 'הבניין שלם', 'section.upTo': 'מוצג עד {floor}', 'section.explode': 'הפרדת קומות', 'section.closed': 'סגור', 'section.hint': 'החיתוך מסתיר את כל מה שמעל הקומה שבחרתם.',
    // photo
    'photo.intro': 'תמונה סופית של המבט הנוכחי, מחושבת קרן אחר קרן. ככל שיש יותר דגימות התמונה נקייה יותר.', 'photo.samples': 'דגימות לפיקסל', 'photo.start': 'התחלת צילום', 'photo.stop': 'עצירה', 'photo.again': 'צילום חדש', 'photo.save': 'שמירת PNG', 'photo.quick': 'שמירת המסך הנוכחי', 'photo.running': 'מחשבים את התמונה', 'photo.done': 'התמונה מוכנה', 'photo.none': 'הצילום המלא לא זמין כאן. אפשר לשמור את התצוגה כפי שהיא.', 'photo.saved': 'התמונה נשמרה', 'photo.failed': 'לא הצלחנו לשמור את התמונה', 'photo.of': '{a} מתוך {b}', 'photo.left': 'נותרו כ־{t}', exposure: 'בהירות', 'photo.min': '{n} דק׳', 'photo.sec': '{n} שנ׳',
    // quality
    'q.auto': 'אוטומטית', 'q.low': 'חסכונית', 'q.medium': 'בינונית', 'q.high': 'גבוהה', 'q.ultra': 'מרבית', 'q.autoNow': 'כרגע: {q}', 'q.measured': 'נמדד עכשיו', 'q.fps': 'תמונות בשנייה', 'q.ms': 'אלפיות שנייה לתמונה', 'q.scale': 'רזולוציה פנימית', 'q.tris': 'משולשים', 'q.hint': 'במצב אוטומטי הרזולוציה הפנימית משתנה כדי לשמור על תנועה חלקה.', 'q.wait': 'המדידה תתחיל כשהמודל ירוץ',
    // share
    'share.intro': 'הקישור שומר את המבט, השעה, הקומה וכל בחירות העיצוב.', 'share.copy': 'העתקת הקישור', 'share.copied': 'הקישור הועתק', 'share.send': 'שליחה', 'share.manual': 'סמנו את הקישור והעתיקו אותו', 'share.link': 'קישור למצב הנוכחי', 'share.includes': 'מה נשמר בקישור', 'share.view': 'המבט הנוכחי, לכיוון {dir}', 'share.fits': ['עיצוב של משרד אחד', 'עיצוב של {n} משרדים'],
    // modes
    'mode.walk': 'הליכה חופשית', 'mode.walkHint': 'W A S D או לחיצה על הרצפה כדי ללכת, גרירה כדי להסתכל', 'mode.walkTouch': 'אגודל שמאל הולך, אגודל ימין מסתכל', 'mode.outside': 'מחוץ לבניין', lift: 'מעלית', 'lift.ask': 'לאיזו קומה?', 'tour.prev': 'התחנה הקודמת', 'tour.next': 'התחנה הבאה', 'tour.pause': 'השהיה', 'tour.play': 'המשך', recentre: 'מרכוז המבט', 'mode.tour': 'סיור מודרך', 'mode.stop': 'סיום הסיור', 'mode.looking': 'מבט ל{dir}', 'mode.flip': 'לצד השני של הבניין', 'mode.flipShort': 'לצד השני', 'mode.step': 'תחנה {i} מתוך {n}', 'mode.exitWalk': 'סיום ההליכה', 'compass': 'מצפן. המבט לכיוון {deg}°, {dir}',
    // help
    'help.title': 'איך מתמצאים', 'help.move': 'תנועה', 'help.mouse': 'עכבר', 'help.touch': 'מגע', 'help.keys': 'מקלדת',
    'help.s1': 'בחרו קומה ברצועת הבניין.', 'help.s2': 'בחרו משרד בתוכנית.', 'help.s3': 'היכנסו למשרד, החליפו ריהוט וגוונים, והסתכלו החוצה משני הצדדים.',
    'c.drag': 'גרירה', 'c.wheel': 'גלגלת', 'c.right': 'גרירה בלחצן ימני', 'c.click': 'לחיצה על משרד', 'c.one': 'אצבע אחת', 'c.pinch': 'צביטה', 'c.two': 'שתי אצבעות', 'c.tap': 'נגיעה במשרד', 'c.dbl': 'לחיצה כפולה', 'c.dtap': 'נגיעה כפולה', 'c.floor': 'לחיצה על הרצפה', 'c.thumb': 'אגודל שמאל',
    'a.orbit': 'סיבוב סביב הבניין', 'a.zoom': 'התקרבות והתרחקות', 'a.pan': 'הזזת המבט', 'a.pick': 'פתיחת כרטיס המשרד', 'a.enter': 'כניסה למשרד', 'a.stroll': 'הליכה בתוך הבניין', 'a.other': 'מהמשרד לצד השני', 'a.tour': 'השהיית הסיור והמשך', 'a.floors': 'קומות 1 עד 10', 'a.ground': 'קומת הקרקע והגג', 'a.views': 'תפריט המבטים', 'a.section': 'חתך והפרדת קומות', 'a.photo': 'צילום', 'a.time': 'שעה אחורה או קדימה', 'a.hide': 'הסתרה והצגה של הממשק', 'a.lang': 'עברית או אנגלית', 'a.esc': 'סגירה או יציאה', 'a.help': 'החלון הזה', 'a.walk': 'תנועה בזמן הליכה',
    // about
    'about.title': 'על המודל',
    'about.plans': 'מתוך התוכניות',
    'about.survey': 'ממדידות וממפות',
    'about.assumed': 'מה שהשלמנו',
    'about.list': 'כל ההנחות, אחת אחת', 'about.listNote': 'רישום העבודה של הצוות, בשפת המקור.', 'about.missing': 'מה חסר', 'about.used': 'מה הנחנו', 'about.conf': 'ביטחון {n}%', 'about.credits': 'קרדיטים ורישיונות', 'about.fonts': 'גופנים: Assistant ו־Manrope, ברישיון SIL Open Font.', 'about.contact': 'לפרטים ולתיאום פגישה', 
    // the sheet states its numbers through variables: heights come from levels.json, counts from offices.json
    'about.lead': 'המודל נבנה מתוכניות ומהדמיות, ולא מצילומים של בניין קיים. כאן כתוב מה נלקח מהתוכניות, מה מדדנו ומה השלמנו בעצמנו.',
    'about.p1': 'קווי המתאר, הקירות, המידות והשטחים של קומות 1–{floors}, מתוכניות הקומה שבחוברת מדצמבר 2026. השטחים המוצגים הם השטחים המודפסים.', 'about.p2': 'חלוקת הפנים והריהוט במצב ״לפי התוכנית״.', 'about.p3': '{floors} קומות משרדים, כמו בתוכניות ובטקסט של היזם. בהדמיות נראות 9.',
    'about.s0': 'גובה הקומות לא פורסם. מדדנו אותו בהדמיות המקוריות שבאתר הפרויקט, אחרי ששחזרנו את מיקום המצלמה לפי רשת החלונות שבתוכניות: {storey} מ׳ לקומה (ביטחון של כ־90%) ו־{ground} מ׳ לקומת הקרקע (כ־85%). הגג נמצא בגובה {roof} מ׳ מעל רחבת הכניסה.', 'about.s1': 'מיקום הבניין וכיוונו, הרחובות והסביבה: תצלומי אוויר, OpenStreetMap ומודל הגבהים של Copernicus.', 'about.s2': 'מסלול השמש: חישוב אסטרונומי ל־21 באפריל. זריחה {rise}, שקיעה {set}.',
    'about.a1': 'קומת הקרקע והגג: לא פורסמה להם תוכנית, והם סודרו לפי ההדמיות.', 'about.a2': 'מעליות: בטקסט של היזם 7, בתוכנית הקומה הטיפוסית 5. המודל נצמד לתוכנית.', 'about.a3': 'החניון התת־קרקעי לא נכלל במודל.', 'about.a4': 'חלופות התכנון והחומרים הן הצעות עיצוב, ולא מפרט.', 'about.a5': 'שמות העסקים, האנשים, הרכבים, העצים והנוף הרחוק הם להמחשה.',
    'about.legal': 'התוכניות, ההדמיות והמידות להמחשה בלבד. מחייבים רק מסמכים חתומים של היזם.',
    // location (published by the developer)
    place: 'מיקום', 'place.where': 'דרך בר יהודה, צומת השלום, נשר', 'place.drive': 'דקות נסיעה', 'place.note': 'זמנים משוערים, לפי פרסומי היזם.', 'place.min': 'כ־{n} דק׳', 'place.site': 'לאתר הפרויקט', 'place.newTab': 'נפתח בלשונית חדשה', 'place.building': 'הבניין במספרים',
    'place.checkpost': 'צומת צ׳ק פוסט', 'place.yagur': 'צומת יגור', 'place.technion': 'הטכניון', 'place.tunnels': 'מנהרות הכרמל', 'place.central': 'מרכזית המפרץ', 'place.denya': 'הוד הכרמל ודניה', 'place.uni': 'אוניברסיטת חיפה', 'place.port': 'נמל חיפה ונמל המפרץ',
    'place.f1': 'מ״ר, בערך', 'place.f2': 'קומות משרדים', 'place.b1': 'קומת מסחר ברחוב', 'place.b2': 'חניון תת־קרקעי עם הכנה לטעינת רכב חשמלי', 'place.b3': 'מרפסת גג', 'place.b4': 'מרפסות קומתיות',
    home: 'חזרה למבט הפתיחה', prevOffice: 'המשרד הקודם', nextOffice: 'המשרד הבא', L00d: 'לובי, בתי קפה וחנויות', L11d: 'מרפסת הגג', hintFloor: 'בחרו קומה כדי לראות את התוכנית והמשרדים', gotIt: 'הבנתי', newLang: 'השפה הוחלפה לעברית', openFit: 'תכנון פנים', 'mode.at': '{office}, {floor}',
  },
  en: {
    dir: 'ltr', langName: 'English', otherLang: 'עב', switchLang: 'מעבר לעברית',
    close: 'Close', back: 'Back', reset: 'Reset', undo: 'Undo', m2: 'm²', exit: 'Exit', sample: 'Sample data', sampleTip: 'Data for this floor is still being prepared. A sample plan is shown meanwhile.',
    illustration: 'Renderings and plans are for illustration only.', 
    'boot.data': 'Loading the building data', 'boot.engine': 'Preparing the view', 'boot.materials': 'Materials and textures', 'boot.sky': 'Sky and light', 'boot.rt': 'Reflections', 'boot.building': 'The building', 'boot.interiors': 'Offices and furniture', 'boot.site': 'Street and planting', 'boot.far': 'The landscape', 'boot.ui': 'Almost ready',
    'boot.files': '{done} of {total} files', 'boot.mb': '{mb} MB', 'boot.webgl': 'This browser cannot show 3D (WebGL2). Please try an up-to-date browser or another computer.', 'boot.fail': 'The model failed to load. Refresh the page to try again.',
    views: 'Views', walk: 'Walk', section: 'Section', photo: 'Photo', share: 'Share', quality: 'Quality', help: 'Help', about: 'About the model', hide: 'Hide interface', show: 'Show interface', more: 'More', floorsTab: 'Floors', lightTab: 'Time', menu: 'Main menu', hiddenHint: 'Interface hidden. Press H to bring it back', hiddenTouch: 'Interface hidden. Tap the eye to bring it back',
    'floors.nav': 'Floors of the building', L00s: 'G', L11s: 'Roof', offices: ['1 office', '{n} offices'], areaTotal: '{a} m² of offices', areaRange: '{a}–{b} m² each', areaEach: '{a} m²', prevFloor: 'One floor down', nextFloor: 'One floor up',
    'floor.plan': 'Plan of {floor}', 'floor.none': 'The plan of this floor is not available yet.', 'floor.noOffices': 'There are no offices on this floor.', 'floor.views': 'The view from this floor', 'floor.list': 'Offices on this floor', grip: 'Panel height', enlarge: 'Enlarge plan', shrink: 'Shrink plan',
    road: 'Bar-Yehuda Road', lobbyEntrance: 'Lobby entrance', north: 'North', N: 'N', legend: 'Office number and area in m²', legendMod: 'Your fit-out', shotsHere: 'Views on this floor',
    'room.lobby': 'Lobby', 'room.retail': 'Retail', 'room.terrace': 'Terrace', 'room.balcony_shared': 'Shared balcony', 'room.balcony_assigned': 'Private balcony', 'room.mamad': 'Shelter', 'room.utility': 'Services', 'room.corridor': 'Corridor', 'room.stairs': 'Stairs', 'room.wc_m': 'Restrooms', 'room.wc_f': 'Restrooms', 'room.wc_acc': 'Accessible restroom', 'room.shaft': 'Shaft',
    'status.available': 'Available', 'status.reserved': 'Reserved', 'status.sold': 'Sold',
    office: 'Office {no}', officeArea: 'Office area', faces: 'Faces {list}', and: ' and ', balcony: 'Private balcony, {a} m²', 'office.views': 'The view', 'office.lookTo': 'Step inside and look {dir}', 'office.fit': 'Fit-out', 'office.palette': 'Materials and colours', 'office.applyFloor': 'Apply to whole floor', 'office.applied': 'Fit-out applied to {n} offices, {floor}', 'office.revert': 'Back to the original plan', compare: 'Compare', before: 'Before', after: 'After', 'office.noViews': 'No viewpoint has been set for this office yet.',
    'sum.desks': 'Desks', 'sum.seats': 'Meeting seats', 'sum.rooms': 'Rooms', 'sum.treat': 'Treatment rooms', 'sum.density': 'm² per desk', 'sum.none': 'An empty shell, ready for your own plan', 'sum.title': 'What fits in', 'sum.wait': 'Counting the furniture…',
    'zone.open': 'Open work', 'zone.private': 'Private rooms', 'zone.meeting': 'Meeting', 'zone.lounge': 'Lounge', 'zone.kitchen': 'Kitchenette', 'zone.reception': 'Reception', 'zone.clinic': 'Treatment',
    'layout.plan': 'As planned', 'layout.open': 'Open space', 'layout.exec': 'Executive', 'layout.clinic': 'Clinic', 'layout.studio': 'Studio', 'layout.shell': 'Shell',
    'layoutd.plan': 'Partitions and furniture exactly as drawn in the floor plan.', 'layoutd.open': 'Shared desks, a meeting room and a kitchenette.', 'layoutd.exec': 'Private offices along the façade and a large boardroom.', 'layoutd.clinic': 'Treatment rooms, reception and a waiting area.', 'layoutd.studio': 'A high table, work corners and a lounge.', 'layoutd.shell': 'No partitions and no furniture.',
    'palette.oak': 'Oak', 'palette.graphite': 'Graphite', 'palette.sand': 'Sand', 'palette.olive': 'Olive',
    'dir.n': 'north', 'dir.ne': 'north-east', 'dir.e': 'east', 'dir.se': 'south-east', 'dir.s': 'south', 'dir.sw': 'south-west', 'dir.w': 'west', 'dir.nw': 'north-west',
    'see.sw': 'Nesher and the Carmel ridge, across Bar-Yehuda Road', 'see.nw': 'HaShalom junction, Check Post and Haifa Bay', 'see.n': 'Zevulun Valley, the Krayot and Haifa Bay', 'see.ne': 'The Lakes Park and the Lower Galilee hills', 'see.se': 'The Carmel slopes towards Yagur', 'see.s': 'The Carmel slopes',
    'seen.sw': 'Carmel', 'seen.nw': 'The bay', 'seen.n': 'The Krayot', 'seen.ne': 'The lakes', 'seen.se': 'Yagur', 'seen.s': 'Carmel',
    time: 'Time', 'time.slider': 'Time of day', lights: 'Building lights', 'lights.auto': 'Auto', 'lights.on': 'On', 'lights.off': 'Off', weather: 'Weather', 'weather.clear': 'Clear', 'weather.clouds': 'Cloudy', 'weather.wet': 'After rain', 
    'phase.night': 'Night', 'phase.dawn': 'Dawn', 'phase.morning': 'Morning', 'phase.noon': 'Noon', 'phase.afternoon': 'Afternoon', 'phase.golden': 'Golden hour', 'phase.blue': 'Blue hour',
    'views.street': 'From the street', 'views.air': 'From the air', 'views.inside': 'Inside', 'views.tours': 'Guided tours', 'views.walk': 'Walk freely through the building', 'views.walkd': 'Start in the lobby, then go to any floor', 'views.spin': 'Slow turn', 'views.spind': 'The building turns slowly while nobody touches it', stops: ['1 stop', '{n} stops'], 
    'shot.dusk_corner': 'Corner at dusk', 'shot.sw_facade': 'Bar-Yehuda façade', 'shot.rear': 'North façade', 'shot.entrance': 'Entrance plaza', 'shot.cafe': 'Street café', 'shot.roof_terrace': 'Roof terrace', 'shot.aerial_roof': 'Roof from above', 'shot.aerial_dusk': 'Aerial, dusk', 'shot.lobby': 'Lobby', 'shot.elevator_lobby': 'Elevator lobby', 'shot.office_sw': 'Office, Carmel side', 'shot.office_ne': 'Office, lakes side', 'shot.aerial_day': 'Aerial, day', 'shot.street_day': 'Bar-Yehuda by day', 'shot.top': 'Straight down',
    'section.cut': 'Cut', 'section.whole': 'Whole building', 'section.upTo': 'Shown up to {floor}', 'section.explode': 'Separate the floors', 'section.closed': 'Closed', 'section.hint': 'The cut hides everything above the floor you choose.',
    'photo.intro': 'A final image of the current view, traced ray by ray. More samples give a cleaner picture.', 'photo.samples': 'Samples per pixel', 'photo.start': 'Start', 'photo.stop': 'Stop', 'photo.again': 'New photo', 'photo.save': 'Save PNG', 'photo.quick': 'Save the screen as it is', 'photo.running': 'Tracing the image', 'photo.done': 'The image is ready', 'photo.none': 'Full photo mode is not available here. You can save the view as it is.', 'photo.saved': 'Image saved', 'photo.failed': 'The image could not be saved', 'photo.of': '{a} of {b}', 'photo.left': 'about {t} left', exposure: 'Brightness', 'photo.min': '{n} min', 'photo.sec': '{n} s',
    'q.auto': 'Auto', 'q.low': 'Economy', 'q.medium': 'Medium', 'q.high': 'High', 'q.ultra': 'Maximum', 'q.autoNow': 'now: {q}', 'q.measured': 'Measured now', 'q.fps': 'frames per second', 'q.ms': 'ms per frame', 'q.scale': 'internal resolution', 'q.tris': 'triangles', 'q.hint': 'On auto, the internal resolution changes to keep the motion smooth.', 'q.wait': 'Starts measuring once the model is running',
    'share.intro': 'The link keeps your view, the time, the floor and every fit-out choice.', 'share.copy': 'Copy link', 'share.copied': 'Link copied', 'share.send': 'Send', 'share.manual': 'Select the link and copy it', 'share.link': 'Link to what you see now', 'share.includes': 'Saved in the link', 'share.view': 'The current view, looking {dir}', 'share.fits': ['Fit-out of 1 office', 'Fit-out of {n} offices'],
    'mode.walk': 'Free walk', 'mode.walkHint': 'W A S D or a click on the floor to walk, drag to look', 'mode.walkTouch': 'Left thumb walks, right thumb looks', 'mode.outside': 'Outside the building', lift: 'Elevator', 'lift.ask': 'Which floor?', 'tour.prev': 'Previous stop', 'tour.next': 'Next stop', 'tour.pause': 'Pause', 'tour.play': 'Continue', recentre: 'Centre the view', 'mode.tour': 'Guided tour', 'mode.stop': 'End tour', 'mode.looking': 'Looking {dir}', 'mode.flip': 'To the other side of the building', 'mode.flipShort': 'Other side', 'mode.step': 'Stop {i} of {n}', 'mode.exitWalk': 'End walk', 'compass': 'Compass. Looking {deg}°, {dir}',
    'help.title': 'Finding your way', 'help.move': 'Moving around', 'help.mouse': 'Mouse', 'help.touch': 'Touch', 'help.keys': 'Keyboard',
    'help.s1': 'Choose a floor on the building strip.', 'help.s2': 'Choose an office on the plan.', 'help.s3': 'Step inside, change furniture and colours, and look out on both sides.',
    'c.drag': 'Drag', 'c.wheel': 'Wheel', 'c.right': 'Right-button drag', 'c.click': 'Click an office', 'c.one': 'One finger', 'c.pinch': 'Pinch', 'c.two': 'Two fingers', 'c.tap': 'Tap an office', 'c.dbl': 'Double-click', 'c.dtap': 'Double-tap', 'c.floor': 'Click the floor', 'c.thumb': 'Left thumb',
    'a.orbit': 'Orbit the building', 'a.zoom': 'Move closer or away', 'a.pan': 'Shift the view', 'a.pick': 'Open the office card', 'a.enter': 'Step into an office', 'a.stroll': 'Walk inside the building', 'a.other': 'From the office to the other side', 'a.tour': 'Pause and continue a tour', 'a.floors': 'Floors 1 to 10', 'a.ground': 'Ground floor and roof', 'a.views': 'Views menu', 'a.section': 'Section and separation', 'a.photo': 'Photo', 'a.time': 'Earlier or later', 'a.hide': 'Hide and show the interface', 'a.lang': 'Hebrew or English', 'a.esc': 'Close or leave', 'a.help': 'This window', 'a.walk': 'Move while walking',
    'about.title': 'About the model',
    'about.plans': 'From the plans',
    'about.survey': 'From surveys and maps',
    'about.assumed': 'What we filled in',
    'about.list': 'Every assumption, one by one', 'about.listNote': 'The working log of the team.', 'about.missing': 'Missing', 'about.used': 'Assumed', 'about.conf': '{n}% confidence', 'about.credits': 'Credits and licences', 'about.fonts': 'Typefaces: Assistant and Manrope, SIL Open Font License.', 'about.contact': 'Details and appointments', 
    'about.lead': 'The model was made from plans and renderings, not from photographs of a finished building. This page says what comes from the plans, what we measured and what we filled in ourselves.',
    'about.p1': 'Outlines, walls, dimensions and areas of floors 1–{floors}, from the floor plans in the brochure of December 2026. The areas shown are the printed ones.', 'about.p2': 'Partitions and furniture in the “As planned” fit-out.', 'about.p3': '{floors} office floors, as in the plans and in the developer’s text. The renderings show 9.',
    'about.s0': 'Storey heights have not been published. We measured them in the original renderings on the project website, after recovering the camera position from the window grid of the plans: {storey} m per storey (about 90% confidence) and {ground} m for the ground floor (about 85%). The roof is {roof} m above the entrance plaza.', 'about.s1': 'Position and orientation, streets and surroundings: aerial photographs, OpenStreetMap and the Copernicus elevation model.', 'about.s2': 'The path of the sun: computed for 21 April. Sunrise {rise}, sunset {set}.',
    'about.a1': 'Ground floor and roof: no plan of them has been published; they follow the renderings.', 'about.a2': 'Elevators: 7 in the developer’s text, 5 on the typical floor plan. The model follows the plan.', 'about.a3': 'The underground car park is not part of the model.', 'about.a4': 'The alternative fit-outs and materials are design proposals, not a specification.', 'about.a5': 'Shop names, people, vehicles, trees and the distant landscape are illustrative.',
    'about.legal': 'Plans, renderings and dimensions are for illustration only. Only documents signed by the developer are binding.',
    place: 'Location', 'place.where': 'Bar-Yehuda Road, HaShalom junction, Nesher', 'place.drive': 'Minutes by car', 'place.note': 'Approximate times, as published by the developer.', 'place.min': '~{n} min', 'place.site': 'Project website', 'place.newTab': 'opens in a new tab', 'place.building': 'The building in numbers',
    'place.checkpost': 'Check Post junction', 'place.yagur': 'Yagur junction', 'place.technion': 'The Technion', 'place.tunnels': 'Carmel Tunnels', 'place.central': 'HaMifratz Central', 'place.denya': 'Hod HaCarmel and Denya', 'place.uni': 'University of Haifa', 'place.port': 'Haifa Port and the Bay Port',
    'place.f1': 'm², approximately', 'place.f2': 'office floors', 'place.b1': 'Shops and cafés at street level', 'place.b2': 'Underground parking, prepared for EV charging', 'place.b3': 'Rooftop terrace', 'place.b4': 'Balconies on the office floors',
    home: 'Back to the opening view', prevOffice: 'Previous office', nextOffice: 'Next office', L00d: 'Lobby, cafés and shops', L11d: 'The roof terrace', hintFloor: 'Choose a floor to see its plan and offices', gotIt: 'Got it', newLang: 'Language changed to English', openFit: 'Fit-out', 'mode.at': '{office}, {floor}',
  },
};

let lang = 'he';
export const getLang = () => lang;
export function setLang(l) { lang = DICT[l] ? l : 'he'; document.documentElement.lang = lang; document.documentElement.dir = DICT[lang].dir; }
export const rtl = () => DICT[lang].dir === 'rtl';
const put = (v, q) => (q ? v.replace(/\{(\w+)\}/g, (m, k) => (q[k] === undefined ? m : q[k])) : v);
export function t(key, vars) { const v = DICT[lang][key] ?? DICT.en[key]; return v === undefined ? key : put(Array.isArray(v) ? v[1] : v, vars); }
export const has = key => DICT[lang][key] !== undefined;
/** counting: n('offices', 11) -> "11 משרדים" / "11 offices" */
export function n(key, count) { const v = DICT[lang][key]; return put(count === 1 ? v[0] : v[1], { n: num(count) }); }
export const num = (v, digits = 0) => (Number.isFinite(+v) ? (+v).toLocaleString('en-US', { maximumFractionDigits: digits, minimumFractionDigits: 0 }) : '–');
/** isolates a left-to-right fragment (codes, units, formulas) inside Hebrew text */
export const ltr = v => `\u2066${v}\u2069`;
export const clock = x => { const m = Math.round(x * 60); return `${String(Math.floor(m / 60) % 24).padStart(2, '0')}:${String(m % 60).padStart(2, '0')}`; };
/** bilingual name from data: {name_he, name_en} */
export const nameOf = (o, fallback = '') => (o && (o[`name_${lang}`] || o.name_en || o.name_he)) || fallback;
export const SECTORS = ['n', 'ne', 'e', 'se', 's', 'sw', 'w', 'nw'];
export const dirName = b => t(`dir.${SECTORS[Math.round((((b % 360) + 360) % 360) / 45) % 8]}`);
/** what lies in a compass direction, from the site photographs */
export const sector = b => { b = ((b % 360) + 360) % 360; return b < 52 ? 'n' : b < 100 ? 'ne' : b < 165 ? 'se' : b < 200 ? 's' : b < 285 ? 'sw' : b < 350 ? 'nw' : 'n'; };
