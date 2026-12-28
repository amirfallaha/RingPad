<div dir="rtl">

# 1. اليد

**العربية** · [English](../controller.md) · [الصفحة الأولى](../../README.ar.md)

يأخذ هذا نحو عشر دقائق. أولاً تصنع نسخة احتياطية، ثم نسختك من برنامج RingPad، ثم تركّبه.

## قبل أن تبدأ

- ويندوز 10 أو 11، وكابل USB
- [Python 3](https://www.python.org/)، ثم مرة واحدة: `pip install hidapi`
- هذا المشروع: زر *Code* ثم *Download ZIP*، وفك ضغطه
- أغلق تطبيق 8BitDo

كل الأوامر تُكتب في PowerShell داخل مجلد المشروع. ابدأ بهذا:

</div>

```powershell
mkdir backups, build
```

<div dir="rtl">

## النسخة الاحتياطية

شغّل اليد ووصّلها بالكابل. هذا الأمر يقرأ فقط:

</div>

```powershell
python tools/u2w_read_flash.py --start 0 --length 0x80000 --verify -o backups/controller-full.bin
```

<div dir="rtl">

احفظ نسخة ثانية من هذا الملف في مكان آمن. فيه بيانات اقتران يدك، فلا **تنشره أبداً**.

## اصنع البرنامج

هذا الأمر يعمل على الملفات فقط:

</div>

```powershell
python tools/make_image.py patches/ringpad-controller-v12.patch.json backups/controller-full.bin build/ringpad-controller-v12.bin --save-stock backups/controller-stock.bin
```

<div dir="rtl">

إذا كان إصدار يدك مختلفاً فإنه يتوقف هنا ولا يصنع شيئاً.

## التركيب

**1. وضع الإنقاذ:** أطفئ اليد، واضغط **LB + RB** مع الاستمرار، ووصّل الكابل وأنت ضاغط.

**2. انظر أولاً.** هذا الأمر يقرأ فقط ويقول لك ماذا سيفعل:

</div>

```powershell
python tools/flash.py --image build/ringpad-controller-v12.bin --base backups/controller-stock.bin
```

<div dir="rtl">

**3. ركّب.** لا تفصل الكابل حتى ينتهي (نحو نصف دقيقة):

</div>

```powershell
python tools/flash.py --image build/ringpad-controller-v12.bin --base backups/controller-stock.bin --execute
```

<div dir="rtl">

اكتب <code dir="ltr">--image</code> و<code dir="ltr">--base</code> دائماً كما في الأعلى. بدونهما يبحث `flash.py` عن تعديل آخر ليس من RingPad.

الآن اضغط **المربع + النجمة** مع الاستمرار، فتظهر نسبة الشحن على الحلقتين. الباقي في صفحة [طريقة الاستعمال](usage.md).

## إذا انقطع التركيب

ادخل وضع الإنقاذ مرة ثانية وأعد الأمر الأخير. الأدوات لا تكتب أبداً على الجزء الذي فيه وضع الإنقاذ.

## الرجوع إلى الأصلي

في وضع الإنقاذ:

</div>

```powershell
python tools/flash.py --restore backups/controller-stock.bin --execute
```

<div dir="rtl">

التالي: [2. الدونغل](dongle.md)

</div>
