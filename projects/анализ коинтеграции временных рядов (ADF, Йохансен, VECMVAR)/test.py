import sys
import pandas as pd
import numpy as np
from statsmodels.tsa.vector_ar.vecm import VECM, select_order, select_coint_rank
from statsmodels.tsa.stattools import adfuller
from statsmodels.tsa.api import VAR
import warnings
import openpyxl  # требуется pandas для чтения .xlsx
warnings.filterwarnings('ignore')

# ---------------------- Загрузка данных ----------------------
data = pd.read_excel("tt.xlsx")

date_column = 'data'
if date_column in data.columns:
    data[date_column] = pd.to_datetime(data[date_column])
    data.set_index(date_column, inplace=True)

target = 'y'
if target not in data.columns:
    print(f"ОШИБКА: Столбец '{target}' не найден в данных.")
    sys.exit()

predictors = [col for col in data.columns if col != target]
if not predictors:
    print("ОШИБКА: Нет переменных-предикторов для анализа.")
    sys.exit()

print(f"Целевая переменная: {target}")
print(f"Найдено предикторов: {len(predictors)} – {predictors}\n")


# ---------------------- 1. ТЕСТ ДИКИ-ФУЛЕРА ----------------------
def adf_test(series):
    """Возвращает (ADF-статистика, p-value)"""
    result = adfuller(series.dropna(), autolag='AIC')
    return result[0], result[1]


def integration_order(series):
    """
    Определяет порядок интегрированности.
    Возвращает:
        order : 0, 1 или 2 (2 означает I(2) или выше)
        adf_level, p_level : результаты для уровней
        adf_diff1, p_diff1 : результаты для первых разностей (None, если I(0))
    """
    adf_level, p_level = adf_test(series)
    if p_level <= 0.05:
        return 0, adf_level, p_level, None, None

    d1 = series.diff().dropna()
    adf_d1, p_d1 = adf_test(d1)
    if p_d1 <= 0.05:
        return 1, adf_level, p_level, adf_d1, p_d1

    return 2, adf_level, p_level, adf_d1, p_d1


# ---------------------- Вспомогательные функции ----------------------
def select_best_spec_lag(data_subset, maxlags=4):
    """
    Выбор спецификации и лага для VECM по BIC.
    Гарантирует k_ar_diff >= 1.
    """
    specs = {'ci': 0, 'li': 1}
    best_bic = np.inf
    best_spec, best_det, best_lag = 'ci', 0, 1

    for spec, det in specs.items():
        try:
            res = select_order(data_subset, maxlags=maxlags, deterministic=spec)
            bic = np.array(res.bic)
            if len(bic) > 1:                 # отбрасываем lag = 0 (индекс 0)
                bic = bic[1:]
                opt = int(np.argmin(bic))
                if bic[opt] < best_bic:
                    best_bic = bic[opt]
                    best_spec = spec
                    best_det = det
                    best_lag = opt + 1
        except Exception:
            continue
    return best_spec, best_det, best_lag


def johansen_test(data_subset, det_order, k_ar_diff):
    """Тест Йохансена (trace), возвращает ранг и таблицу значений."""
    try:
        rres = select_coint_rank(data_subset, det_order=det_order,
                                 k_ar_diff=k_ar_diff, method='trace')
        trace = rres.test_stats
        crit = rres.crit_vals

        crit_5 = crit[:, 1] if crit.ndim == 2 else (crit if crit.ndim == 1 else crit[0])

        rank = 0
        for i in range(len(trace)):
            if trace[i] > crit_5[i]:
                rank = i + 1
            else:
                break
        return rank, trace, crit_5
    except Exception:
        return None, None, None


def safe_diff(df, times):
    """Применяет diff() несколько раз."""
    for _ in range(times):
        df = df.diff().dropna()
    return df


def pick_var_lag(var_model, maxlags):
    """Выбирает лаг для VAR по BIC, гарантируя >= 1."""
    try:
        lres = var_model.select_order(maxlags=maxlags)
        lag = lres.bic
        if lag is None or not isinstance(lag, int) or lag < 1:
            lag = 1
    except Exception:
        lag = 1
    return lag


# ---------------------- Главный цикл по предикторам ----------------------
for xvar in predictors:
    print("=" * 70)
    print(f"АНАЛИЗ ПАРЫ: {target} ~ {xvar}")
    print("=" * 70)

    pair = data[[target, xvar]].copy().dropna()
    n_obs = len(pair)
    if n_obs < 20:
        print(f"⚠️ Слишком мало наблюдений ({n_obs}). Пропускаем.\n")
        continue

    # 1. ADF для уровней и первых разностей
    ord_y, adf_y0, p_y0, adf_y1, p_y1 = integration_order(pair[target])
    ord_x, adf_x0, p_x0, adf_x1, p_x1 = integration_order(pair[xvar])

    print("1. ТЕСТ ДИКИ-ФУЛЕРА (ADF)")
    print("-" * 60)
    print(f"{'Переменная':<12} {'Уровни ADF':>12} {'Уровни p':>10} {'Разн. ADF':>12} {'Разн. p':>10} {'Порядок':>8}")
    print("-" * 60)

    def fmt(v):
        return f"{v:.4f}" if v is not None else "-"

    print(f"{'y':<12} {fmt(adf_y0):>12} {fmt(p_y0):>10} {fmt(adf_y1):>12} {fmt(p_y1):>10} {'I('+str(ord_y)+')':>8}")
    print(f"{xvar:<12} {fmt(adf_x0):>12} {fmt(p_x0):>10} {fmt(adf_x1):>12} {fmt(p_x1):>10} {'I('+str(ord_x)+')':>8}")

    # Проверка одинакового порядка интегрированности
    if ord_y != ord_x:
        print(f"\n⚠️ Ряды разного порядка (y: I({ord_y}), {xvar}: I({ord_x})). "
              f"Коинтеграционный анализ невозможен.\n")
        continue

    if ord_y == 0:
        print(f"\nОба ряда стационарны I(0). Коинтеграционный анализ не применим. "
              f"Оцениваем VAR в уровнях.")
        try:
            vm = VAR(pair)
            lag = pick_var_lag(vm, min(4, n_obs // 10))
            vfit = vm.fit(maxlags=lag)
            print(f"\nVAR в уровнях (лаг = {lag}):")
            print(vfit.summary())
        except Exception as e:
            print(f"Ошибка оценки VAR: {e}")
        print()
        continue

    # --- I(2+) : классический VECM неприменим без доп. ограничений --------------
    if ord_y >= 2:
        print(f"\nРяды I({ord_y}). Классический VECM для I(2) некорректен. "
              f"Оцениваем VAR в разностях порядка {ord_y}.")
        try:
            d_data = safe_diff(pair, ord_y)
            vm = VAR(d_data)
            lag = pick_var_lag(vm, min(4, len(d_data) // 10))
            vfit = vm.fit(maxlags=lag)
            print(f"\nVAR в разностях порядка {ord_y} (лаг = {lag}):")
            print(vfit.summary())
        except Exception as e:
            print(f"Ошибка оценки VAR: {e}")
        print()
        continue

    # --- Оба I(1): тест Йохансена → VECM или VAR в разностях --------------------
    print("\n2. ТЕСТ ЙОХАНСЕНА И ОЦЕНКА МОДЕЛИ")
    print("-" * 60)

    maxlags = max(1, min(4, n_obs // 10))
    best_spec, best_det, best_lag = select_best_spec_lag(pair, maxlags=maxlags)
    print(f"Выбрана спецификация: '{best_spec}' (det_order={best_det}), k_ar_diff={best_lag}")

    rank, trace_stats, crit_5 = johansen_test(pair, best_det, best_lag)
    if rank is None:
        print("Ошибка при выполнении теста Йохансена.\n")
        continue

    print("\nРезультаты теста на ранг коинтеграции (trace, 5%):")
    for i, (tr, cr) in enumerate(zip(trace_stats, crit_5)):
        dec = "отвергаем H0" if tr > cr else "не отвергаем H0"
        print(f"  r <= {i}: trace = {tr:.4f}, crit(5%) = {cr:.4f}  → {dec}")

    # 2.2 VECM при r > 0
    if rank > 0:
        print(f"\n✅ Коинтеграция обнаружена (ранг = {rank}). Оцениваем VECM.")
        try:
            vecm = VECM(pair, k_ar_diff=best_lag, coint_rank=rank,
                        deterministic=best_spec)
            vfit = vecm.fit()

            beta = vfit.beta
            alpha = vfit.alpha

            print("\nДолгосрочные коинтеграционные соотношения (β):")
            for i in range(rank):
                vec = beta[:, i]
                terms = [f"{pair.columns[j]}*{vec[j]:.4f}" for j in range(len(vec))]
                print(f"  CI{i+1}: {' + '.join(terms)} ≈ 0")

            print("\nСкорости корректировки (α):")
            for j, name in enumerate(pair.columns):
                for i in range(rank):
                    print(f"  Δ{name} по CI{i+1}: {alpha[j, i]:.4f}")

            print("\n" + vfit.summary())
        except Exception as e:
            print(f"Ошибка оценки VECM: {e}")

    # 2.2 VAR в разностях при r = 0
    else:
        print(f"\n Коинтеграция не обнаружена (r = 0). Оцениваем VAR в первых разностях.")
        try:
            dpair = pair.diff().dropna()
            vm = VAR(dpair)
            lag = pick_var_lag(vm, maxlags)
            vfit = vm.fit(maxlags=lag)
            print(f"\nVAR в разностях (лаг = {lag}):")
            print(vfit.summary())
        except Exception as e:
            print(f"Ошибка оценки VAR: {e}")

    print("\n" + "=" * 70 + "\n")

print("АНАЛИЗ ЗАВЕРШЁН.")