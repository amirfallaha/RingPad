<div dir="rtl">

# 2. الدونغل

[English](../dongle.md) · **العربية** · [الصفحة الأولى](../../README.ar.md)

تحتاج إليه فقط لأزرار الكمبيوتر ووضع الماوس **بلا كابل**. اعمل [الخطوة الأولى](controller.md) قبله.

أغلق تطبيق 8BitDo، وأطفئ اليد، وركّب الدونغل في الكمبيوتر. لا تحتاج إلى ضغط أي زر على الدونغل.

## احفظ الأصلي

هذا الأمر يقرأ فقط:

</div>

```powershell
python tools/flash_dongle.py --save-stock backups/dongle-stock.bin
```

<div dir="rtl">

## اصنع البرنامج

</div>

```powershell
python tools/make_image.py patches/ringpad-dongle.patch.json backups/dongle-stock.bin build/ringpad-dongle.bin
```

<div dir="rtl">

إذا كان إصدار الدونغل مختلفاً فإنه يتوقف هنا ولا يصنع شيئاً.

## التركيب

انظر أولاً. هذا الأمر يقرأ فقط:

</div>

```powershell
python tools/flash_dongle.py --new build/ringpad-dongle.bin --stock backups/dongle-stock.bin
```

<div dir="rtl">

ثم ركّب. لا تفصل الدونغل حتى ينتهي (نحو دقيقة):

</div>

```powershell
python tools/flash_dongle.py --new build/ringpad-dongle.bin --stock backups/dongle-stock.bin --execute
```

<div dir="rtl">

إذا فُصل الدونغل أثناء ذلك فإنه يعيد برنامجه الأصلي وحده عند التشغيل التالي.

مع أي يد أخرى، ومع يد ليس عليها RingPad، يعمل الدونغل كما كان.

## الرجوع إلى الأصلي

</div>

```powershell
python tools/flash_dongle.py --back --stock backups/dongle-stock.bin --execute
```

<div dir="rtl">

التالي: [3. الإضافة](addon.md)

</div>
