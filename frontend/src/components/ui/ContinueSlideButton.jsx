/*
 * From Uiverse.io by AKAspidey01 - https://uiverse.io/AKAspidey01/orange-donkey-78
 * MIT License, Copyright (c) AKAspidey01 (Sai Ganesh)
 */

export function ContinueSlideButton({ onClick, disabled = false, label = 'Continue' }) {
  return (
    <button
      type="button"
      onClick={onClick}
      disabled={disabled}
      className="group relative h-10 w-[152px] overflow-hidden rounded-xl border border-border bg-white text-center text-xs font-bold text-navy shadow-xs transition-all cursor-pointer disabled:pointer-events-none disabled:opacity-50"
    >
      <div className="absolute left-1 top-1 z-10 flex h-8 w-9 items-center justify-center rounded-lg bg-primary text-white duration-500 group-hover:w-[142px]">
        <svg
          xmlns="http://www.w3.org/2000/svg"
          viewBox="0 0 1024 1024"
          className="h-4 w-4"
          aria-hidden="true"
        >
          <path
            d="M800 480H160a32 32 0 1 0 0 64h640a32 32 0 1 0 0-64z"
            fill="currentColor"
          />
          <path
            d="M786.752 512 521.344 777.344a32 32 0 0 0 45.312 45.312l288-288a32 32 0 0 0 0-45.312l-288-288a32 32 0 1 0-45.312 45.312L786.752 512z"
            fill="currentColor"
          />
        </svg>
      </div>
      <span className="inline-block translate-x-4">{label}</span>
    </button>
  );
}
