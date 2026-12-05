import { describe, expect, it, vi } from "vitest";
import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import { BannerStudio } from "../components/BannerStudio";
import type { Banner } from "../types";

describe("BannerStudio mini-editor", () => {
  it("renders VPN banner constructor, layer/position tabs, and triggers generate callback", async () => {
    const onGenerate = vi.fn().mockResolvedValue(undefined);
    const onUpload = vi.fn().mockResolvedValue(undefined);
    const onDelete = vi.fn().mockResolvedValue(undefined);
    const existing: Banner[] = [];

    render(
      <BannerStudio
        banners={existing}
        onGenerate={onGenerate}
        onUpload={onUpload}
        onDelete={onDelete}
      />,
    );

    expect(screen.getByText(/Конструктор верхнего баннера/i)).toBeInTheDocument();
    const brandInput = screen.getByLabelText(/Заголовок \/ бренд/i);
    fireEvent.change(brandInput, { target: { value: "Template Brand" } });

    // Switch to Size & Position tab and apply preset
    fireEvent.click(screen.getByRole("button", { name: /Размер и позиция/i }));
    fireEvent.click(screen.getByRole("button", { name: /Под видео/i }));

    // Switch to Alpha layers tab
    fireEvent.click(screen.getByRole("button", { name: /Картинки с альфа-каналом/i }));
    expect(screen.getByText(/Добавить PNG слой/i)).toBeInTheDocument();

    const submitBtn = screen.getByRole("button", { name: /Сгенерировать баннер/i });
    fireEvent.click(submitBtn);

    await waitFor(() => {
      expect(onGenerate).toHaveBeenCalledTimes(1);
      expect(onGenerate.mock.calls[0][0].brand_name).toBe("Template Brand");
      expect(onGenerate.mock.calls[0][0].top_margin).toBe(1320);
    });

    // Switch to upload tab
    fireEvent.click(screen.getByRole("button", { name: /Загрузить свой файл/i }));
    expect(screen.getByText(/MP4, WebM с альфа-каналом или GIF/i)).toBeInTheDocument();
  });
});
