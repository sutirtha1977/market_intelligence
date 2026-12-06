# import talib

# # Print all available indicators
# print(talib.get_functions())

# # Print indicators category-wise
# for category, indicators in talib.get_function_groups().items():
#     print(f"\n{category}")
#     print(", ".join(indicators))
import talib
import inspect

print(talib.SUPERTREND)
print(inspect.signature(talib.SUPERTREND))
print(talib.SUPERTREND.__doc__)