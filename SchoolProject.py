import pandas as pd
import streamlit as st

st.title('Анализатор табличных данных')
dataframe = None

# Проверка файла и его заргузка. Поддерживаются типы .xlsx и .csv. Используем st.stop(), чтобы программа не пыталась считать статистику, пока таблицы нет
uploaded_file = st.file_uploader('Загрузите файл (.xlsx или .csv)')
if uploaded_file is not None:
    if uploaded_file.name.endswith('.xlsx'):
        dataframe = pd.read_excel(uploaded_file, header = None)
    elif uploaded_file.name.endswith('.csv'):
        dataframe = pd.read_csv(uploaded_file, header = None, sep = None, engine = 'python')
    else:
        st.error('Формат файла не поддерживается. Пожалуйста, выберите корректный формат файла')
if dataframe is None:
    st.stop()

raw_rows, raw_cols = dataframe.shape

# Заменяем наиболее распространенные обозначения "пустоты" в ячейке на тип данных NaN, чтобы было проще чистить
dataframe.replace(['', '_', '-', '—', 'н/д', 'нет данных'], pd.NA, inplace = True)

# Удаляем полностью пустые строки и столбцы, в них нет полезной информации. Пересчитываем индексы, чтобы строки снова нумеровались с нуля
dataframe.dropna(how = 'all', inplace = True)
dataframe.dropna(axis = 1, how = 'all', inplace = True)
dataframe.reset_index(drop = True, inplace = True)



# Преобразуем нестандартные форматы записи числа (например "1 234" или "1'234") в привычный для машины (1234).
# Если ячейка пустая, не трогаем. Затем убираем самые типичные разделители. Пытаемся сделать числом, если не получается - это строка, игнорируем (errors = 'coerce')
def to_number(x):
    if pd.isna(x):
        return pd.NA
    else:
        s = str(x).strip().replace(',', '.').replace(' ', '').replace('\xa0', '').replace("−", "-").replace("–", "-").replace('%', '').rstrip("*†¹²³")
        return pd.to_numeric(s, errors = 'coerce')

# Среди первых 25 строк (или всей таблицы, если она короче) ищем две, на которых данные расположены плотно. Если занято хотя бы 30% ячеек, скорее всего, началась основная таблица
# Первая такая строка - заголовки столбцов, следующая - начало данных. Функция должна срабатывать на большинстве типично устроенных таблиц
table_headers, data_start = None, 0
for i in range(min(25, len(dataframe) - 1)):
    if dataframe.iloc[i].notna().mean() >= 0.3 and dataframe.iloc[i + 1].notna().mean() >= 0.3:
        data_start = i + 1
        table_headers = i
        break

# Библиотека streamlit не допускает столбцов без имени или с одинаковыми именами
# Для подстраховки добавляем столбцу порядковый номер. Если столбец с таким именем уже есть, нумеруем отдельно (Итог 1, Итог 2...)
# Если в исходной таблице названия нет, просто пишем "Столбец (порядковый номер)"
if table_headers is not None:
    cols = []
    for k, val in enumerate(dataframe.iloc[table_headers]):
        if pd.notna(val):
            cols.append(f"{val} ({k + 1})")
        else:
            cols.append(f"Столбец {k + 1}")
    dataframe.columns = cols
else:
    cols = []
    for k in range(dataframe.shape[1]):
        cols.append(f"Столбец {k + 1}")
    dataframe.columns = cols

# Аналогично находим конец полезных данных
data_end = len(dataframe) - 1
for i in range(len(dataframe) - 1, 0, -1):
    if dataframe.iloc[i].notna().mean() >= 0.3 and dataframe.iloc[i - 1].notna().mean() >= 0.3:
        data_end = i
        break

dataframe = dataframe[data_start:data_end + 1].reset_index(drop=True)   # Отсекаем отобранные "бесполезные" строки

# Столбцы, в которых хотя половина ячеек - числа, вероятнее всего, содержат числовую информацию (в иных случаях число могло оказаться где-то случайно).
# Пытаемся сделать числом, не получается - это строка, игнорируем
for col in dataframe.columns:
    converted = dataframe[col].map(to_number)
    if converted.notna().mean() >= 0.5:
        dataframe[col] = pd.to_numeric(converted, errors = 'coerce')

st.header('Очищенная таблица')
st.markdown('*Представлены первые 50 строк*')
st.caption("Наведите курсор на правый верхний угол таблицы, чтобы скрыть лишние столбцы (значок глаза) или найти нужное значение (значок лупы).")
st.dataframe(dataframe.head(50))

# Предоставляем возможность скачать очищенную таблицу в формате .csv
csv_data = dataframe.to_csv(index=False).encode('utf-8-sig')
st.download_button(label = 'Скачать очищенную таблицу в формате .csv', data = csv_data, file_name = 'cleandata.csv', mime = 'text/csv')

# Считаем и выводим, сколько "бесполезных" строк и столбцов убрали, и сколько пустых ячеек в данных осталось
clean_rows, clean_cols = dataframe.shape
deleted_rows, deleted_cols = raw_rows - clean_rows, raw_cols - clean_cols
remaining_nans = int(dataframe.isna().sum().sum())

col1, col2, col3 = st.columns(3)
col1.metric("Удалено лишних строк", deleted_rows)
col2.metric("Удалено пустых столбцов", deleted_cols)
col3.metric("Пропусков в данных", remaining_nans)

st.subheader('Фильтрация')
st.write('Выберите столбцы, данные по которым вы хотите анализировать')
dataframe_copy = dataframe.copy()     # Для анализа используем копию таблицы, чтобы при рассчете статистики не испортить полную очищенную
numeric_cols = dataframe.select_dtypes('number').columns
# Организуем фильтрацию. Пользователь выбирает необходимый показатель, из него отдельные значения.
# Затем выбирает числовой диапазон, по которому анализируется этот показатель
cols_to_filter = st.multiselect('Выберите столбцы для фильтрации', dataframe.columns)
for col in cols_to_filter:
    if col in numeric_cols:
        min_val = float(dataframe[col].min())
        max_val = float(dataframe[col].max())
        if min_val < max_val:
            val_range = st.slider(f'Укажите диапазон значений для {col}', min_val, max_val, (min_val, max_val))
            dataframe_copy = dataframe_copy[(dataframe_copy[col] >= val_range[0]) & (dataframe_copy[col] <= val_range[1])]
    else:
        options = dataframe[col].dropna().unique()
        selected_options = st.multiselect(f'Выберите значения из {col}', options)
        if len(selected_options) > 0:
            dataframe_copy = dataframe_copy[dataframe_copy[col].isin(selected_options)]

st.header('Статистические показатели')

# Выводим стандартную статистику по отфильтрованным столбцам с пояснениями (по числовым данным)
if len(numeric_cols) > 0:
    st.subheader('По числовым данным')
    rus_stat_names = {'count': 'Количество значений',
                      'mean': 'Среднее арифметическое',
                      'std': 'Стандартное отклонение',
                      'min': 'Минимальное значение',
                      '25%': '25% квартиль',
                      '50%': 'Медиана (50% квартиль)',
                      '75%': '75% квартиль',
                      'max': 'Максимальное значение'}
    stats = dataframe_copy.describe().round(2).rename(index = rus_stat_names)
    stats.loc['Размах'] = stats.loc['Максимальное значение'] - stats.loc['Минимальное значение']
    for col in numeric_cols:
        a = dataframe_copy[col].dropna()
        q1, q3 = a.quantile(0.25), a.quantile(0.75)
        iqr = q3 - q1
        outliers = int(((a < q1 - 1.5 * iqr) | (a > q3 + 1.5 * iqr)).sum())
        stats.loc['Выбросы', col] = outliers
    st.dataframe(stats)
    st.caption('Среднее арифметическое - сумма всех значений, делённая на их количество. Показывает центральное значение распределения')
    st.caption('Стандартное отклонение - мера разброса: насколько значения в среднем отклоняются от среднего арифметического. '
               'Маленькое значение - данные сгруппированы вокруг среднего, большое - есть разброс или выбросы - аномально маленькие/большие значения')
    st.caption('25% квартиль - 25% значений меньше этого числа')
    st.caption('Медиана (50% квартиль) - значение, которое делит упорядоченную выборку пополам: половина значений меньше, половина больше. Устойчива к выбросам.')
    st.caption('75% квартиль - 75% значений меньше этого числа')
    st.caption('Размах - разница между наибольшим и наименьшими значениями')
if len(numeric_cols) >= 2:
    correlation_matrix = dataframe_copy.corr(numeric_only = True)
    st.dataframe(correlation_matrix)
    st.caption('Это матрица корреляций. Она показывает связь между объектами. Показатель ближе к 1 - прямая зависимость (чем больше A, тем больше B). '
               'Показатель ближе к 0 - связи нет или она слабая. Показатель ближе к -1 - обратная связь (чем больше A, тем меньше B)')

# Выводим стандартную статистику по отфильтрованным столбцам с пояснениями (по строковым данным)
char_cols = dataframe_copy.select_dtypes(exclude = 'number').columns
if len(char_cols) > 0:
    st.subheader('По строковым данным')
    rus_stat_names_str = {'count': 'Количество значений', 'unique': 'Уникальных значений', 'top': 'Самое часто встречающееся значение',
                          'freq': 'Сколько раз встретилось самое частое значение'}
    st.dataframe(dataframe_copy[char_cols].describe().rename(index = rus_stat_names_str))

# Построение столбчатой диаграммы. Выбриаем, категорию (что сравниваем), значение (по какому показателю сравниваем), способ рассчета (как посчитать итог: среднее/количество...)
st.header('Графики')
if len(char_cols) > 0 and len(numeric_cols) > 0:
    st.subheader('Столбчатая диаграмма')
    x_col = st.selectbox('Выберите что вы хотите сравнить', dataframe_copy[char_cols].columns)
    y_col = st.selectbox('Выберите, по какому показателю нужно произвести сравнение', dataframe_copy[numeric_cols].columns)
    methods = {'Среднее арифметическое' : 'mean', 'Медиана' : 'median', 'Количество' : 'count', 'Сумма' : 'sum'}
    chosen_method = st.selectbox('Выберите, что нужно сделать с показателем', methods)
    chosen = dataframe_copy.groupby(x_col)[y_col].agg(methods[chosen_method])
    chosen = chosen.sort_values(ascending = False).head(20)
    st.bar_chart(chosen, sort = False, horizontal=True)

# Построение точечной диаграммы. Выбираем два числовых показателя. Показывает связи между объектами, позволяет увидеть выбросы
if len(numeric_cols) >= 2:
    st.subheader('Точечная диаграмма')
    x_dot_col = st.selectbox('Выберите первый показатель', dataframe_copy[numeric_cols].columns)
    y_dot_col = st.selectbox('Выберите второй показатель', dataframe_copy[numeric_cols].columns)
    st.scatter_chart(data = dataframe_copy, x = x_dot_col, y = y_dot_col, size = 20)

