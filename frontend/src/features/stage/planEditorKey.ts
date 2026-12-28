const fieldKeys: Record<string, string> = {
  medicine_numb: 'MedicineNumb',
  series_numb: 'SeriesNumb',
  stage: 'Stage',
  stage_1: 'Stage_1',
  stage_2: 'Stage_2',
  stage_3: 'Stage_3',
}

export const planEditorKey = (key: string): string => fieldKeys[key] ?? key
