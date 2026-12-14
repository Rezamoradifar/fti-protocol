// Labels shared by the membership form and its read-only availability message.
const catalog=[
 ['Increase units','زيادة الوحدات','Birimi artır','增加单位','Добавить единицу','Aumentar unidades','افزایش تعداد یونیت'],
 ['Decrease units','تقليل الوحدات','Birimi azalt','减少单位','Уменьшить количество','Reducir unidades','کاهش تعداد یونیت'],
 ['Enter whole units','أدخل عدداً صحيحاً من الوحدات','Tam birim girin','请输入整数','Введите целое число','Introduce unidades enteras','تعداد یونیت را به عدد صحیح وارد کن'],
 ['The hourly period has ended and settlement is overdue. The operator must complete settlement and check the Keeper before units can be added. No membership transaction has been sent.',
 'انتهت الساعة ولم تتم التسوية. يجب على المشغّل إكمال التسوية وفحص Keeper قبل إضافة وحدات. لم تُرسل معاملة عضوية.',
 'Saatlik dönem bitti. Operatör ödemeyi tamamlayıp Keeper hizmetini kontrol edene kadar birim eklenemez. Üyelik işlemi gönderilmedi.',
 '本时段已结束，结算逾期。运营方须完成结算并检查 Keeper 后才能添加单位。尚未发送会员交易。',
 'Часовой период завершён. Оператор должен завершить расчёт и проверить Keeper, чтобы можно было добавить единицы. Транзакция не отправлена.',
 'El periodo ha terminado. El operador debe completar la liquidación y revisar el Keeper antes de añadir unidades. No se ha enviado ninguna transacción.',
 'دورهٔ ساعتی تمام شده و تسویه عقب افتاده. تا وقتی اپراتور تسویه را کامل و سرویس Keeper را بررسی کند، خرید یونیت بسته است. تراکنشی برای خرید ارسال نشده است.'],
 ['Settlement is in progress. Wait for completion and refresh before adding units.','التسوية جارية. انتظر اكتمالها ثم حدّث الصفحة.','Ödeme sürüyor. Tamamlanınca yenileyin.','结算进行中，请在完成后刷新。','Идёт расчёт. Обновите страницу после завершения.','Liquidación en curso. Actualiza cuando termine.','تسویه در حال انجام است. پس از پایان آن، صفحه را تازه کن.'],
 ['Contract data is unavailable. Refresh before adding units.','بيانات العقد غير متاحة. حدّث قبل إضافة وحدات.','Sözleşme verisi yok. Birim eklemeden önce yenileyin.','暂时无法读取合约，请刷新。','Нет данных контракта. Обновите страницу.','Datos del contrato no disponibles. Actualiza la página.','اطلاعات قرارداد در دسترس نیست. پیش از خرید، صفحه را تازه کن.'],
 ['Membership is paused. Adding units is unavailable.','العضوية متوقفة مؤقتاً. لا يمكن إضافة وحدات.','Üyelik duraklatıldı. Birim eklenemiyor.','会员功能已暂停，无法添加。','Участие приостановлено. Добавление недоступно.','Membresía en pausa. No se pueden añadir unidades.','عضویت موقتاً متوقف است و نمی‌توان یونیت اضافه کرد.'],
 ['Membership is frozen by governance. Adding units is unavailable.','تم تجميد العضوية بقرار الحوكمة. لا يمكن إضافة وحدات.','Yönetim üyeliği dondurdu. Birim eklenemiyor.','治理已冻结会员功能，无法添加。','Участие заморожено решением совета. Добавление недоступно.','La gobernanza ha congelado la membresía. No se pueden añadir unidades.','عضویت با تصمیم شورا متوقف شده و امکان افزایش یونیت وجود ندارد.'],
 ['Contract timing is unavailable. Refresh before adding units.','توقيت العقد غير متاح. حدّث الصفحة.','Sözleşme saati okunamadı. Yenileyin.','无法读取合约时间，请刷新。','Нет времени контракта. Обновите страницу.','Hora del contrato no disponible. Actualiza la página.','زمان قرارداد در دسترس نیست. پیش از خرید، صفحه را تازه کن.'],
 ['Your membership','عضويتك','Üyeliğiniz','您的会员信息','Ваше участие','Tu membresía','عضویت شما'],
 ['and balances','وأرصدتك','ve bakiyeleriniz','和余额','и баланс','y saldos','و موجودی‌ها'],
 ['View wallet balances, membership units and rewards.','راجع أرصدة المحفظة والوحدات والمكافآت.','Cüzdanınızı, birimlerinizi ve ödüllerinizi inceleyin.','查看钱包余额、会员单位和奖励。','Просматривайте балансы, единицы и награды.','Consulta saldos, unidades y recompensas.','موجودی کیف پول، تعداد یونیت‌ها و پاداش‌ها را اینجا ببین.'],
 ['FTI token','رمز FTI','FTI token','FTI 代币','Токен FTI','Token FTI','توکن FTI'],
 ['and reserve','والاحتياطي','ve rezerv','与储备','и резерв','y reserva','و ذخیرهٔ آن'],
 ['Check the contract price, supply and fees before you trade.','راجع سعر العقد والمعروض والرسوم قبل التداول.','İşlem öncesi sözleşme fiyatını, arzı ve ücretleri inceleyin.','交易前请查看合约价格、供应和费用。','Проверьте цену, предложение и комиссии до обмена.','Consulta el precio, la oferta y las comisiones antes de operar.','قبل از معامله، قیمت قرارداد، عرضه و کارمزدها را بررسی کن.']
];
const entries=new Map(catalog.map(row=>[row[0],row]));
const column={en:0,ar:1,tr:2,'zh-CN':3,ru:4,es:5,fa:6};
export const deskText=(key,lang)=>entries.get(key)?.[column[lang]];
