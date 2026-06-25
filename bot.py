import os
from pathlib import Path
from datetime import datetime
from dotenv import load_dotenv
from openpyxl import Workbook
from telegram import Update, ReplyKeyboardMarkup, KeyboardButton, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import Application, CommandHandler, MessageHandler, CallbackQueryHandler, ConversationHandler, ContextTypes, filters

from database import init_db, create_parcel, search_parcels, get_parcel, mark_paid, mark_issued, today_parcels, all_parcels

load_dotenv()
BOT_TOKEN = os.getenv('BOT_TOKEN')
ADMIN_IDS = [int(x) for x in os.getenv('ADMIN_IDS', '').replace(' ', '').split(',') if x]

MENU = ReplyKeyboardMarkup([
    [KeyboardButton('📦 Новая посылка'), KeyboardButton('🔍 Найти')],
    [KeyboardButton('📋 Сегодня'), KeyboardButton('📊 Отчет Excel')],
    [KeyboardButton('ℹ️ Помощь')]
], resize_keyboard=True)

TALON, CAR, NAME, PHONE, PLACES, ROUTE, AMOUNT, COMMENT, SEARCH = range(9)


def money(v):
    try:
        return f"{float(v):,.0f}".replace(',', ' ') + ' ₸'
    except Exception:
        return f"{v} ₸"


def card(p: dict) -> str:
    paid = 'Да' if p.get('paid') else 'Нет'
    return (
        f"📦 Запись №{p['id']}\n"
        f"Талон: {p.get('talon_no') or '-'}\n"
        f"Машина: {p.get('car_no') or '-'}\n"
        f"ФИО: {p.get('recipient_name') or '-'}\n"
        f"Телефон: {p.get('phone') or '-'}\n"
        f"Мест: {p.get('places') or '-'}\n"
        f"Маршрут: {p.get('route') or '-'}\n"
        f"Сумма: {money(p.get('amount') or 0)}\n"
        f"Статус: {p.get('status') or '-'}\n"
        f"Оплачено: {paid}\n"
        f"Создано: {p.get('created_at') or '-'}\n"
        f"Комментарий: {p.get('comment') or '-'}"
    )


def parcel_buttons(parcel_id: int):
    return InlineKeyboardMarkup([
        [InlineKeyboardButton('💰 Оплачено', callback_data=f'paid:{parcel_id}'),
         InlineKeyboardButton('✅ Выдано', callback_data=f'issued:{parcel_id}')]
    ])


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        'Cargo Talon Bot запущен.\n\nВыберите действие кнопкой ниже.',
        reply_markup=MENU
    )


async def help_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        'Команды:\n'
        '/new — новая посылка\n'
        '/search текст — поиск\n'
        '/today — записи за сегодня\n'
        '/report — Excel-отчет\n\n'
        'Можно пользоваться кнопками в меню.',
        reply_markup=MENU
    )


async def new_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data['new'] = {}
    await update.message.reply_text('Введите номер талона. Если нет — напишите 0.')
    return TALON


async def talon(update: Update, context: ContextTypes.DEFAULT_TYPE):
    v = update.message.text.strip()
    context.user_data['new']['talon_no'] = '' if v == '0' else v
    await update.message.reply_text('Введите № машины/автобуса. Если нет — 0.')
    return CAR


async def car(update: Update, context: ContextTypes.DEFAULT_TYPE):
    v = update.message.text.strip()
    context.user_data['new']['car_no'] = '' if v == '0' else v
    await update.message.reply_text('Введите ФИО получателя.')
    return NAME


async def name(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data['new']['recipient_name'] = update.message.text.strip()
    await update.message.reply_text('Введите телефон получателя.')
    return PHONE


async def phone(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data['new']['phone'] = update.message.text.strip()
    await update.message.reply_text('Введите количество мест.')
    return PLACES


async def places(update: Update, context: ContextTypes.DEFAULT_TYPE):
    txt = update.message.text.strip()
    try:
        val = int(txt)
        if val < 1:
            raise ValueError
    except ValueError:
        await update.message.reply_text('Введите число, например: 1')
        return PLACES
    context.user_data['new']['places'] = val
    await update.message.reply_text('Введите маршрут, например: Алматы → Караганда.')
    return ROUTE


async def route(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data['new']['route'] = update.message.text.strip()
    await update.message.reply_text('Введите сумму доставки, например: 3500.')
    return AMOUNT


async def amount(update: Update, context: ContextTypes.DEFAULT_TYPE):
    txt = update.message.text.strip().replace(',', '.')
    try:
        float(txt)
    except ValueError:
        await update.message.reply_text('Введите сумму числом, например: 3500')
        return AMOUNT
    context.user_data['new']['amount'] = txt
    await update.message.reply_text('Комментарий. Если комментария нет — 0.')
    return COMMENT


async def comment(update: Update, context: ContextTypes.DEFAULT_TYPE):
    v = update.message.text.strip()
    context.user_data['new']['comment'] = '' if v == '0' else v
    parcel_id = create_parcel(context.user_data['new'], update.effective_user.id)
    p = get_parcel(parcel_id)
    await update.message.reply_text('✅ Запись сохранена:\n\n' + card(p), reply_markup=parcel_buttons(parcel_id))
    await update.message.reply_text('Главное меню:', reply_markup=MENU)
    return ConversationHandler.END


async def cancel(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data.clear()
    await update.message.reply_text('Отменено.', reply_markup=MENU)
    return ConversationHandler.END


async def search_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text('Введите телефон, ФИО, № талона, № машины или № записи.')
    return SEARCH


async def search_text(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.message.text.strip()
    rows = search_parcels(q)
    if not rows:
        await update.message.reply_text('Ничего не найдено.', reply_markup=MENU)
        return ConversationHandler.END
    for p in rows:
        await update.message.reply_text(card(p), reply_markup=parcel_buttons(p['id']))
    await update.message.reply_text('Поиск завершен.', reply_markup=MENU)
    return ConversationHandler.END


async def search_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = ' '.join(context.args).strip()
    if not q:
        await update.message.reply_text('Напишите так: /search 8707')
        return
    rows = search_parcels(q)
    if not rows:
        await update.message.reply_text('Ничего не найдено.', reply_markup=MENU)
        return
    for p in rows:
        await update.message.reply_text(card(p), reply_markup=parcel_buttons(p['id']))


async def buttons(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    action, parcel_id_s = query.data.split(':')
    parcel_id = int(parcel_id_s)
    if action == 'paid':
        mark_paid(parcel_id)
        p = get_parcel(parcel_id)
        await query.edit_message_text('💰 Отмечено как оплачено.\n\n' + card(p), reply_markup=parcel_buttons(parcel_id))
    elif action == 'issued':
        mark_issued(parcel_id, query.from_user.id)
        p = get_parcel(parcel_id)
        await query.edit_message_text('✅ Посылка выдана.\n\n' + card(p))


async def today(update: Update, context: ContextTypes.DEFAULT_TYPE):
    rows = today_parcels()
    if not rows:
        await update.message.reply_text('За сегодня записей нет.', reply_markup=MENU)
        return
    total = sum(float(p.get('amount') or 0) for p in rows)
    issued = sum(1 for p in rows if p.get('status') == 'Выдана')
    await update.message.reply_text(
        f'📋 Сегодня записей: {len(rows)}\n'
        f'Выдано: {issued}\n'
        f'Сумма: {money(total)}',
        reply_markup=MENU
    )
    for p in rows[:10]:
        await update.message.reply_text(card(p), reply_markup=parcel_buttons(p['id']))


def make_report(rows):
    reports = Path(__file__).with_name('reports')
    reports.mkdir(exist_ok=True)
    filename = reports / f"cargo_report_{datetime.now().strftime('%Y%m%d_%H%M%S')}.xlsx"
    wb = Workbook()
    ws = wb.active
    ws.title = 'Cargo'
    headers = ['ID', 'Талон', 'Машина', 'ФИО', 'Телефон', 'Мест', 'Маршрут', 'Сумма', 'Статус', 'Оплачено', 'Создано', 'Выдано', 'Комментарий']
    ws.append(headers)
    for p in rows:
        ws.append([
            p.get('id'), p.get('talon_no'), p.get('car_no'), p.get('recipient_name'), p.get('phone'),
            p.get('places'), p.get('route'), p.get('amount'), p.get('status'),
            'Да' if p.get('paid') else 'Нет', p.get('created_at'), p.get('issued_at'), p.get('comment')
        ])
    for col in ws.columns:
        max_len = max(len(str(cell.value or '')) for cell in col)
        ws.column_dimensions[col[0].column_letter].width = min(max_len + 2, 40)
    wb.save(filename)
    return filename


async def report(update: Update, context: ContextTypes.DEFAULT_TYPE):
    rows = all_parcels()
    if not rows:
        await update.message.reply_text('Записей нет.', reply_markup=MENU)
        return
    path = make_report(rows)
    await update.message.reply_document(document=path.open('rb'), filename=path.name, caption='📊 Excel-отчет')


async def text_router(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = update.message.text
    if text == '📦 Новая посылка':
        return await new_start(update, context)
    if text == '🔍 Найти':
        return await search_start(update, context)
    if text == '📋 Сегодня':
        return await today(update, context)
    if text == '📊 Отчет Excel':
        return await report(update, context)
    if text == 'ℹ️ Помощь':
        return await help_cmd(update, context)
    await update.message.reply_text('Выберите действие кнопкой ниже.', reply_markup=MENU)


def main():
    if not BOT_TOKEN:
        raise RuntimeError('Не найден BOT_TOKEN. Добавьте переменную окружения BOT_TOKEN в Railway или .env локально.')
    init_db()
    app = Application.builder().token(BOT_TOKEN).build()

    new_conv = ConversationHandler(
        entry_points=[CommandHandler('new', new_start), MessageHandler(filters.Regex('^📦 Новая посылка$'), new_start)],
        states={
            TALON: [MessageHandler(filters.TEXT & ~filters.COMMAND, talon)],
            CAR: [MessageHandler(filters.TEXT & ~filters.COMMAND, car)],
            NAME: [MessageHandler(filters.TEXT & ~filters.COMMAND, name)],
            PHONE: [MessageHandler(filters.TEXT & ~filters.COMMAND, phone)],
            PLACES: [MessageHandler(filters.TEXT & ~filters.COMMAND, places)],
            ROUTE: [MessageHandler(filters.TEXT & ~filters.COMMAND, route)],
            AMOUNT: [MessageHandler(filters.TEXT & ~filters.COMMAND, amount)],
            COMMENT: [MessageHandler(filters.TEXT & ~filters.COMMAND, comment)],
        },
        fallbacks=[CommandHandler('cancel', cancel)],
    )

    search_conv = ConversationHandler(
        entry_points=[MessageHandler(filters.Regex('^🔍 Найти$'), search_start)],
        states={SEARCH: [MessageHandler(filters.TEXT & ~filters.COMMAND, search_text)]},
        fallbacks=[CommandHandler('cancel', cancel)],
    )

    app.add_handler(new_conv)
    app.add_handler(search_conv)
    app.add_handler(CommandHandler('start', start))
    app.add_handler(CommandHandler('help', help_cmd))
    app.add_handler(CommandHandler('search', search_command))
    app.add_handler(CommandHandler('today', today))
    app.add_handler(CommandHandler('report', report))
    app.add_handler(CallbackQueryHandler(buttons))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, text_router))

    print('TalonCargoBot started')
    app.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == '__main__':
    main()
